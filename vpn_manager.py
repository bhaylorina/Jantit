import os
import random
import string
import subprocess
import time
from datetime import datetime
from playwright.sync_api import sync_playwright, TimeoutError as PlaywrightTimeoutError

# --- Configuration ---
SERVER_NAME = "in10"
BASE_URL = f"https://www.vpnjantit.com/create-free-account?type=OpenVPN&server={SERVER_NAME}"
MAX_RETRIES = 4

def generate_random_credentials(length=10):
    chars = string.ascii_lowercase + string.digits
    return (''.join(random.choices(chars, k=length)), 
            ''.join(random.choices(chars, k=length)))

def create_and_download_vpn():
    user, pwd = generate_random_credentials()
    print(f"[{datetime.now()}] Target User: {user}")
    
    with sync_playwright() as p:
        # Real Chrome jaisa behaviour, stealth mode enabled
        browser = p.chromium.launch(headless=True, args=[
            '--no-sandbox', 
            '--disable-setuid-sandbox',
            '--disable-blink-features=AutomationControlled'
        ])
        
        context = browser.new_context(
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
            viewport={"width": 1280, "height": 800}
        )
        page = context.new_page()

        for attempt in range(1, MAX_RETRIES + 1):
            try:
                print(f"\n--- Attempt {attempt} of {MAX_RETRIES} ---")
                print("Navigating to VPN Jantit...")
                # 'domcontentloaded' use kar rahe hain taaki ads load hone par wait na ho
                page.goto(BASE_URL, wait_until="domcontentloaded", timeout=30000)

                # Form fill karo
                print("Filling form...")
                page.fill('input[name="user"]', user)
                page.fill('input[name="pass"]', pwd)

                # Captcha Check logic
                print("Checking for Captchas...")
                
                # 1. Cloudflare Turnstile Check
                if page.locator('.cf-turnstile').count() > 0:
                    print("Cloudflare detected. Trying to click checkbox if visible...")
                    try:
                        # Checkbox click karne ki koshish (agar visible ho)
                        cf_iframe = page.frame_locator('iframe[src*="challenges.cloudflare.com"]')
                        cf_iframe.locator('#challenge-stage').click(timeout=3000)
                    except:
                        pass # Agar invisible hai toh auto-solve hoga

                    print("Waiting for Cloudflare token...")
                    page.wait_for_function(
                        """() => {
                            const input = document.querySelector('input[name="cf-turnstile-response"]');
                            return input && input.value.length > 10;
                        }""",
                        timeout=15000
                    )
                    print("✅ Cloudflare Solved!")

                # 2. hCaptcha Check
                elif page.locator('.h-captcha').count() > 0:
                    print("hCaptcha detected. Trying to click checkbox...")
                    try:
                        hc_iframe = page.frame_locator('iframe[src*="hcaptcha.com"]')
                        hc_iframe.locator('#checkbox').click(timeout=5000)
                    except:
                        pass

                    print("Waiting for hCaptcha token...")
                    page.wait_for_function(
                        """() => {
                            const input = document.querySelector('textarea[name="h-captcha-response"]');
                            return input && input.value.length > 10;
                        }""",
                        timeout=15000
                    )
                    print("✅ hCaptcha Solved!")

                else:
                    print("⚠️ No Captcha found! Reloading page...")
                    time.sleep(2)
                    continue # Loop wapas start karega (Reload)

                # Captcha solve hone ke baad submit karo
                print("Submitting form...")
                page.click('button.cv-submit')

                # Wait karo jab tak account create na ho jaye (Success message)
                print("Waiting for account creation response...")
                page.wait_for_selector('text=Congratulation!', timeout=45000)
                print("🎉 Account successfully created!")

                # Download link dhundho aur download karo
                download_link_selector = 'a[href*="udp-2500"]'
                page.wait_for_selector(download_link_selector)
                
                download_url = page.get_attribute(download_link_selector, 'href')
                if download_url.startswith('/'):
                    download_url = "https://www.vpnjantit.com" + download_url
                    
                print(f"Downloading config from: {download_url}")
                response = context.request.get(download_url)
                
                filename = f"{user}_udp-2500.ovpn"
                with open(filename, "wb") as f:
                    f.write(response.body())
                
                print(f"✅ Saved: {filename}")
                
                # Details text file me save karo
                with open("account_details.txt", "w") as f:
                    f.write(f"Username: {user}-vpnjantit.com\nPassword: {pwd}\nDownloaded: {filename}\nCreated: {datetime.now()}\n")

                browser.close()
                return True # Success! Loop se bahar

            except PlaywrightTimeoutError as e:
                print(f"❌ Timeout Error on attempt {attempt}: Captcha failed to load or solve.")
                print("Reloading page for next attempt...")
                time.sleep(3) # Thoda wait karke retry karega
            except Exception as e:
                print(f"❌ Unexpected Error on attempt {attempt}: {e}")
                time.sleep(3)

        print("All attempts failed. Screenshot saved for debugging.")
        page.screenshot(path="error_screenshot.png")
        browser.close()
        return False

def push_to_github():
    print("🚀 Pushing to GitHub...")
    try:
        subprocess.run(["git", "config", "--global", "user.name", "GitHub Action"], check=True)
        subprocess.run(["git", "config", "--global", "user.email", "action@github.com"], check=True)
        subprocess.run(["git", "add", "."], check=True)
        # Commit fail na ho isliye check laga rahe hain
        subprocess.run(["git", "commit", "-m", "Update VPN configs [skip ci]"], check=True, stderr=subprocess.DEVNULL)
        subprocess.run(["git", "push"], check=True)
        print("✅ Successfully pushed to GitHub.")
    except subprocess.CalledProcessError as e:
        print(f"⚠️ Git push skipped or failed (no changes?): {e}")

if __name__ == "__main__":
    success = create_and_download_vpn()
    if success:
        push_to_github()
    else:
        print("❌ Script failed completely after all retries.")
        exit(1) # Workflow fail mark hoga
