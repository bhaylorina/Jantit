import os
import random
import string
import subprocess
import asyncio
import shutil
from datetime import datetime
from camoufox.async_api import AsyncCamoufox

SERVER_NAME = "in10"
BASE_URL = f"https://www.vpnjantit.com/create-free-account?type=OpenVPN&server={SERVER_NAME}"
MAX_RETRIES = 3

# --- PROXY SETUP ---
# Aapka diya hua SOCKS5 proxy
PROXY_SERVER = "socks5://82.180.146.251:10800"

def generate_random_credentials(length=10):
    chars = string.ascii_lowercase + string.digits
    return (''.join(random.choices(chars, k=length)), 
            ''.join(random.choices(chars, k=length)))

async def create_and_download_vpn():
    user, pwd = generate_random_credentials()
    print(f"[{datetime.now()}] Target User: {user}")
    
    # Proxy dictionary
    proxy_config = {
        "server": PROXY_SERVER
    }

    print(f"Connecting via Proxy: {PROXY_SERVER}")

    async with AsyncCamoufox(
        headless=True, 
        os="windows", 
        #proxy=proxy_config, 
        geoip=True,           
        canvas_noise=False    
    ) as browser:
        
        page = await browser.new_page()

        for attempt in range(1, MAX_RETRIES + 1):
            try:
                print(f"\n--- Attempt {attempt} of {MAX_RETRIES} ---")
                print("Navigating to VPN Jantit...")
                await page.goto(BASE_URL, wait_until="domcontentloaded", timeout=60000)

                print("Filling form...")
                await page.evaluate("""() => {
                    document.querySelector('input[name="user"]').removeAttribute('readonly');
                    document.querySelector('input[name="pass"]').removeAttribute('readonly');
                }""")
                
                await page.fill('input[name="user"]', user)
                await page.fill('input[name="pass"]', pwd)

                print("Checking for Captchas...")
                captcha_found = False

                # --- Cloudflare Turnstile Logic ---
                if await page.locator('.cf-turnstile').count() > 0:
                    captcha_found = True
                    print("Cloudflare detected. Waiting for invisible token...")
                    try:
                        await page.wait_for_function(
                            """() => {
                                const el = document.querySelector('input[name="cf-turnstile-response"]');
                                return el && el.value && el.value.length > 10;
                            }""",
                            timeout=35000 
                        )
                        print("✅ Cloudflare Token Generated!")
                    except Exception:
                        print("⚠️ Cloudflare Token failed. Reloading...")
                        continue 

                # --- hCaptcha Logic ---
                elif await page.locator('.h-captcha').count() > 0:
                    captcha_found = True
                    print("hCaptcha detected. Waiting for invisible token...")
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
                            timeout=35000
                        )
                        print("✅ hCaptcha Token Generated!")
                    except Exception:
                        print("⚠️ hCaptcha Token failed. Reloading...")
                        continue

                if not captcha_found:
                    print("⚠️ No Captcha UI found. Checking for auto-generated token...")
                    await asyncio.sleep(5)
                    if (await page.locator('input[name="cf-turnstile-response"]').count() == 0 
                            and await page.locator('textarea[name="h-captcha-response"]').count() == 0):
                         print("⚠️ No token found. Reloading...")
                         continue

                print("Submitting form...")
                await page.evaluate("document.querySelector('form.cv-form').requestSubmit()")

                print("Waiting for account creation response...")
                
                try:
                    await page.wait_for_selector('text=Congratulation!', timeout=60000)
                    print("🎉 Account successfully created!")
                except Exception as e:
                    print(f"❌ Account creation timed out: {e}")
                    await page.screenshot(path=f"error_attempt_{attempt}.png")
                    continue

                # --- Download Config ---
                print("Finding download link...")
                download_link_selector = 'a[href*="udp-2500"]'
                await page.wait_for_selector(download_link_selector)
                download_url = await page.get_attribute(download_link_selector, 'href')

                if not download_url.startswith("http"):
                    if download_url.startswith("/"):
                        download_url = "https://www.vpnjantit.com" + download_url
                    else:
                        download_url = "https://www.vpnjantit.com/" + download_url

                print(f"Downloading config from: {download_url}")
                response = await page.context.request.get(download_url)
                
                # 🔥 Yahan File Name change kiya gaya hai
                filename = "jantit.ovpn"

                with open(filename, "wb") as f:
                    f.write(await response.body())

                print(f"✅ Saved: {filename}")

                with open("account_details.txt", "w") as f:
                    f.write(f"Username: {user}-vpnjantit.com\nPassword: {pwd}\nDownloaded: {filename}\nCreated: {datetime.now()}\n")

                await browser.close()
                return True

            except Exception as e:
                print(f"❌ Unexpected Error on attempt {attempt}: {e}")
                await asyncio.sleep(5)

        print("All attempts failed. Saving debug screenshot.")
        await page.screenshot(path="error_screenshot.png")
        await browser.close()
        return False

def push_to_github():
    print("🚀 Pushing to Ripple Repository...")
    try:
        # Aapka GitHub Token aur Repo URL
        token = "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"
        repo_url = f"https://{token}@github.com/bhaylorina/Ripple.git"
        
        # Temp folder clean karo agar pehle se hai
        if os.path.exists("temp_ripple"):
            shutil.rmtree("temp_ripple")
            
        # Ripple repo ko clone karo (sirf latest commit)
        subprocess.run(["git", "clone", "--depth", "1", repo_url, "temp_ripple"], check=True)
        
        # Nayi file ko Ripple folder me copy karo
        shutil.copy("jantit.ovpn", "temp_ripple/jantit.ovpn")
        
        # Git config aur push setup
        subprocess.run(["git", "-C", "temp_ripple", "config", "user.name", "GitHub Action"], check=True)
        subprocess.run(["git", "-C", "temp_ripple", "config", "user.email", "action@github.com"], check=True)
        subprocess.run(["git", "-C", "temp_ripple", "add", "jantit.ovpn"], check=True)
        subprocess.run(["git", "-C", "temp_ripple", "commit", "-m", "Auto-update jantit.ovpn [skip ci]"], check=True, stderr=subprocess.DEVNULL)
        subprocess.run(["git", "-C", "temp_ripple", "push"], check=True)
        
        print("✅ Successfully pushed jantit.ovpn to Ripple Repository.")
    except Exception as e:
        print(f"⚠️ Git push failed: {e}")

if __name__ == "__main__":
    success = asyncio.run(create_and_download_vpn())
    if success:
        push_to_github()
    else:
        print("❌ Script failed completely.")
        exit(1)
