import os
import random
import string
import subprocess
import asyncio
from datetime import datetime
from patchright.async_api import async_playwright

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

        for attempt in range(1, MAX_RETRIES + 1):
            try:
                print(f"\n--- Attempt {attempt} of {MAX_RETRIES} ---")
                await page.goto(BASE_URL, wait_until="domcontentloaded", timeout=30000)

                print("Filling form...")
                # Readonly attribute हटाएं
                await page.evaluate("""() => {
                    document.querySelector('input[name="user"]').removeAttribute('readonly');
                    document.querySelector('input[name="pass"]').removeAttribute('readonly');
                }""")
                await page.fill('input[name="user"]', user)
                await page.fill('input[name="pass"]', pwd)

                print("Checking for Captchas...")
                captcha_found = False

                # --- Cloudflare Turnstile ---
                if await page.locator('.cf-turnstile').count() > 0:
                    captcha_found = True
                    print("Cloudflare detected. Waiting for invisible token...")
                    try:
                        # टोकन जनरेट होने का इंतज़ार करें (value > 10)
                        await page.wait_for_function(
                            """() => {
                                const el = document.querySelector('input[name="cf-turnstile-response"]');
                                return el && el.value && el.value.length > 10;
                            }""",
                            timeout=25000 # 25 सेकंड का टाइमआउट
                        )
                        print("✅ Cloudflare Token Generated!")
                    except Exception:
                        print("⚠️ Cloudflare Token failed. Reloading page...")
                        continue # अगली बार फिर से ट्राई करेगा

                # --- hCaptcha ---
                elif await page.locator('.h-captcha').count() > 0:
                    captcha_found = True
                    print("hCaptcha detected. Waiting for invisible token...")
                    # अगर चेकबॉक्स दिख रहा है तो क्लिक करें (वरना इग्नोर करें)
                    try:
                        hc_iframe = page.frame_locator('iframe[title*="hCaptcha"]').first
                        checkbox = hc_iframe.locator("input[type='checkbox']")
                        if await checkbox.is_visible():
                            await checkbox.click()
                    except:
                        pass
                    
                    try:
                        await page.wait_for_function(
                            """() => {
                                const el = document.querySelector('textarea[name="h-captcha-response"]');
                                return el && el.value && el.value.length > 10;
                            }""",
                            timeout=25000
                        )
                        print("✅ hCaptcha Token Generated!")
                    except Exception:
                        print("⚠️ hCaptcha Token failed. Reloading page...")
                        continue

                if not captcha_found:
                    print("⚠️ No Captcha UI found. Checking for auto-generated token...")
                    await asyncio.sleep(5)
                    if (await page.locator('input[name="cf-turnstile-response"]').count() == 0 
                            and await page.locator('textarea[name="h-captcha-response"]').count() == 0):
                         print("⚠️ No token found. Reloading...")
                         continue

                # --- Submit Form ---
                print("Submitting form...")
                # सीधे फॉर्म सबमिट करें
                await page.evaluate("document.querySelector('form.cv-form').requestSubmit()")

                print("Waiting for account creation response...")
                try:
                    await page.wait_for_selector('text=Congratulation!', timeout=45000)
                    print("🎉 Account successfully created!")
                except Exception as e:
                    print(f"❌ Account creation failed or timed out: {e}")
                    await page.screenshot(path=f"error_attempt_{attempt}.png")
                    continue

                # --- Download ---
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
