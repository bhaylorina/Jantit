import os
import re
import time
import json
import random
import string
import subprocess
import requests
from datetime import datetime
from curl_cffi import requests as curl_requests

# --- Configuration ---
ZENROWS_API_KEY = os.environ.get("ZENROWS_API_KEY", "a6e6bc26b343ed37f161779850e9c13aa47b6246")
SERVER_NAME = "in10"
BASE_URL = "https://www.vpnjantit.com"
CREATE_URL = f"{BASE_URL}/create-free-account?type=OpenVPN&server={SERVER_NAME}#create"

def generate_random_credentials(length=10):
    chars = string.ascii_lowercase + string.digits
    username = ''.join(random.choices(chars, k=length))
    password = ''.join(random.choices(chars, k=length))
    return username, password

def create_vpn_account(username, password):
    print(f"[{datetime.now()}] Creating account: {username}")
    
    # js_instructions: fill fields, click submit, then WAIT for the download button
    js_instructions = [
        {"wait_for": "input[name='user']"},
        {"fill": ["input[name='user']", username]},
        {"fill": ["input[name='pass']", password]},
        {"click": "button.cv-submit"},
        {"wait": 35000},  # Wait 35s for the ~30s server processing and page reload
        {"wait_for": ".download-btn"}  # Wait until the download button is actually rendered
    ]
    
    params = {
        "apikey": ZENROWS_API_KEY,
        "url": CREATE_URL,
        "js_render": "true",
        "premium_proxy": "true",
        "original_status": "true",
        "js_instructions": json.dumps(js_instructions)
    }
    
    try:
        response = curl_requests.get("https://api.zenrows.com/v1/", params=params)
        return response.text
    except Exception as e:
        print(f"❌ Request failed: {e}")
        return None

def download_config(response_text, username):
    # Find the udp-2500 download link using regex
    match = re.search(r'href=[\'"](https?://[^\'"]+udp-2500[^\'"]*)[\'"]', response_text)
    if not match:
        print("⚠️ No udp-2500 download link found.")
        return False
    
    download_link = match.group(1)
    print(f"🔗 Found download link: {download_link}")
    
    try:
        file_res = requests.get(download_link)
        filename = f"{username}_udp-2500.ovpn"
        with open(filename, "wb") as f:
            f.write(file_res.content)
        print(f"✅ Downloaded: {filename}")
        return True
    except Exception as e:
        print(f"❌ Download failed: {e}")
        return False

def push_to_github():
    print("🚀 Pushing to GitHub...")
    try:
        subprocess.run(["git", "config", "--global", "user.name", "GitHub Action"], check=True)
        subprocess.run(["git", "config", "--global", "user.email", "action@github.com"], check=True)
        subprocess.run(["git", "add", "."], check=True)
        subprocess.run(["git", "commit", "-m", "Update VPN config"], check=True)
        subprocess.run(["git", "push"], check=True)
        print("✅ Successfully pushed to GitHub.")
    except subprocess.CalledProcessError as e:
        print(f"❌ Git push failed: {e}")

if __name__ == "__main__":
    user, pwd = generate_random_credentials()
    html_response = create_vpn_account(user, pwd)
    
    if html_response and ("Success" in html_response or "download" in html_response):
        print(f"🎉 Account created successfully! Username: {user}")
        if download_config(html_response, user):
            push_to_github()
    else:
        print("❌ Account creation failed or success flag not found.")
