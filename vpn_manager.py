import os
import random
import string
import subprocess
import asyncio
from datetime import datetime
from patchright.async_api import async_playwright
from playwright_captcha import ClickSolver, FrameworkType, CaptchaType

SERVER_NAME = "in10"
BASE_URL = f"https://www.vpnjantit.com/create-free-account?type=OpenVPN&server={SERVER_NAME}"
MAX_RETRIES = 4

def generate_random_credentials(length=10):
    chars = string.ascii_lowercase + string.digits
    return (''.join(random.choices(chars, k=length)), 
            ''.join(random.choices(chars, k=length)))

async def create_and_download_vpn():
    user, pwd = generate_random_credentials()
    print(f"[{datetime.now()}] Target User: {user}")
    
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True, args=[
            '--no-sandbox', 
            '--disable-setuid-sandbox',
            '--disable-blink-features=AutomationControlled'
        ])
        
        context = await browser.new_context(viewport={"width": 1280, "height": 800})
        page = await context.new_page()

        # ✅ सॉल्वर को async with के साथ बनाएँ, पेज पर जाने से पहले
        async with ClickSolver(
            framework=FrameworkType.PATCHRIGHT, 
            page=page,
            max_attempts=2,      # लाइब्रेरी के अंदर भी रिट्राई
            attempt_delay=2
        ) as solver:

            for attempt in range(1, MAX_RETRIES + 1):
                try:
                    print(f"\n--- Attempt {attempt} of {MAX_RETRIES} ---")
                    await page.goto(BASE_URL, wait_until="domcontentloaded", timeout=30000)

                    print("Filling form...")
                    await page.evaluate("""() => {
                        document.querySelector('input[name="user"]').removeAttribute('readonly');
                        document.querySelector('input[name="pass"]').removeAttribute('readonly');
                    }""")
                    await page.fill('input[name="user"]', user)
                    await page.fill('input[name="pass"]', pwd)

                    print("Checking for Captchas...")

                    # === Cloudflare Turnstile ===
                    if await page.locator('.cf-turnstile').count() > 0:
                        print("Cloudflare Turnstile detected. Attempting to solve...")
                        await solver.solve_captcha(
                            captcha_container=page.locator('.cf-turnstile'),
                            captcha_type=CaptchaType.CLOUDFLARE_TURNSTILE
                        )
                        print("✅ Cloudflare Solved!")

                    # === hCaptcha (मैनुअल क्लिक) ===
                    elif await page.locator('.h-captcha').count() > 0:
                        print("hCaptcha detected. Attempting manual click...")
                        try:
                            # iframe को title से पकड़ें (ज़्यादा विश्वसनीय)
                            hc_iframe = page.frame_locator('iframe[title*="hCaptcha"]').first
                            checkbox = hc_iframe.locator("input[type='checkbox']")
                            if await checkbox.is_visible():
                                await checkbox.click()
                                print("hCaptcha checkbox clicked.")
                            else:
                                print("hCaptcha checkbox not visible (invisible mode).")
                        except Exception as e:
                            print(f"hCaptcha click failed (may be invisible): {e}")

                        # टोकन भरने का इंतज़ार करें
                        await page.wait_for_function(
                            """() => {
                                const input = document.querySelector('textarea[name="h-captcha-response"]');
                                return input && input.value.length > 10;
                            }""",
                            timeout=30000
                        )
                        print("✅ hCaptcha Solved!")

                    else:
                        print("⚠️ No Captcha element found. Checking for token...")
                        await asyncio.sleep(5)
                        if (await page.locator('input[name="cf-turnstile-response"]').count() == 0 
                                and await page.locator('textarea[name="h-captcha-response"]').count() == 0):
                             print("⚠️ No token found! Reloading page...")
                             continue

                    print("Submitting form...")
                    await page.evaluate("document.querySelector('form.cv-form').requestSubmit()")

                    print("Waiting for account creation response...")
                    try:
                        await page.wait_for_selector('text=Congratulation!', timeout=45000)
                        print("🎉 Account successfully created!")
                    except Exception as e:
                        print(f"❌ Account creation failed or timed out: {e}")
                        await page.screenshot(path=f"error_attempt_{attempt}.png")
                        continue

                    # === कॉन्फ़िग डाउनलोड ===
                    download_link_selector = 'a[href*="udp-2500"]'
                    await page.wait_for_selector(download_link_selector)
                    download_url = await page.get_attribute(download_link_selector, 'href')
                    if download_url.startswith('/'):
                        download_url = "https://www.vpnjantit.com" + download_url

                    print(f"Downloading config from: {download_url}")
                    response = await context.request.get(download_url)
                    filename = f"{user}_udp-2500.ovpn"
                    with open(filename, "wb") as f:
                        f.write(await response.body())

                    print(f"✅ Saved: {filename}")
                    with open("account_details.txt", "w") as f:
                        f.write(f"Username: {user}-vpnjantit.com\nPassword: {pwd}\nDownloaded: {filename}\nCreated: {datetime.now()}\n")

                    await browser.close()
                    return True

                except Exception as e:
                    print(f"❌ Error on attempt {attempt}: {e}")
                    await asyncio.sleep(3)

        print("All attempts failed. Saving debug screenshot.")
        await page.screenshot(path="error_screenshot.png")
        await browser.close()
        return False

def push_to_github():
    print("🚀 Pushing to GitHub...")
    try:
        subprocess.run(["git", "config", "--global", "user.name", "GitHub Action"], check=True)
        subprocess.run(["git", "config", "--global", "user.email", "action@github.com"], check=True)
        subprocess.run(["git", "add", "."], check=True)
        subprocess.run(["git", "commit", "-m", "Update VPN configs [skip ci]"], check=True, stderr=subprocess.DEVNULL)
        subprocess.run(["git", "push"], check=True)
        print("✅ Successfully pushed to GitHub.")
    except subprocess.CalledProcessError as e:
        print(f"⚠️ Git push skipped or failed (possibly no changes): {e}")

if __name__ == "__main__":
    success = asyncio.run(create_and_download_vpn())
    if success:
        push_to_github()
    else:
        print("❌ Script failed completely.")
        exit(1)
