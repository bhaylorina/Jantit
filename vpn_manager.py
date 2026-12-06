import os
import random
import string
import subprocess
import time
from datetime import datetime
from patchright.sync_api import sync_playwright
from playwright_captcha import ClickSolver, FrameworkType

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
        # Patchright launch with stealth settings
        browser = p.chromium.launch(headless=True, args=[
            '--no-sandbox', 
            '--disable-setuid-sandbox'
        ])
        
        context = browser.new_context(
            viewport={"width": 1280, "height": 800}
            # DO NOT add custom user_agent or extra headers for best stealth
        )
        page = context.new_page()

        # Initialize the captcha solver for Patchright
        solver = ClickSolver(framework=FrameworkType.PATCHRIGHT, page=page)

        for attempt in range(1, MAX_RETRIES + 1):
            try:
                print(f"\n--- Attempt {attempt} of {MAX_RETRIES} ---")
                print("Navigating to VPN Jantit...")
                page.goto(BASE_URL, wait_until="domcontentloaded", timeout=30000)

                print("Filling form...")
                page.fill('input[name="user"]', user)
                page.fill('input[name="pass"]', pwd)

                print("Checking for Captchas...")
                
                # The solver will automatically detect, click, and solve the captcha
                if page.locator('.cf-turnstile').count() > 0:
                    print("Cloudflare Turnstile detected. Attempting to solve...")
                    # The ClickSolver handles the iframe interaction
                    solver.solve_captcha(captcha_container=page.locator('.cf-turnstile'))
                    print("✅ Cloudflare Solved!")
                elif page.locator('.h-captcha').count() > 0:
                    print("hCaptcha detected. Attempting to solve...")
                    solver.solve_captcha(captcha_container=page.locator('.h-captcha'))
                    print("✅ hCaptcha Solved!")
                else:
                    print("⚠️ No visible Captcha found. Checking for token...")
                    # Wait a moment for invisible captchas to generate a token
                    time.sleep(5) 
                    # Check if token was injected
                    if page.locator('input[name="cf-turnstile-response"]').count() == 0 and page.locator('textarea[name="h-captcha-response"]').count() == 0:
                         print("⚠️ No Captcha token found! Reloading page...")
                         continue # Reloads for the next attempt

                print("Submitting form...")
                page.click('button.cv-submit')

                print("Waiting for account creation response...")
                page.wait_for_selector('text=Congratulation!', timeout=45000)
                print("🎉 Account successfully created!")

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
                
                with open("account_details.txt", "w") as f:
                    f.write(f"Username: {user}-vpnjantit.com\nPassword: {pwd}\nDownloaded: {filename}\nCreated: {datetime.now()}\n")

                browser.close()
                return True

            except Exception as e:
                print(f"❌ Error on attempt {attempt}: {e}")
                print("Reloading page for next attempt...")
                time.sleep(3)

        print("All attempts failed. Saving debug screenshot.")
        page.screenshot(path="error_screenshot.png")
        browser.close()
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
        print(f"⚠️ Git push skipped or failed: {e}")

if __name__ == "__main__":
    success = create_and_download_vpn()
    if success:
        push_to_github()
    else:
        print("❌ Script failed completely.")
        exit(1)
