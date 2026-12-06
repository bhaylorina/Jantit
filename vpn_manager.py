import os
import re
import json
import random
import string
import subprocess
import requests
from datetime import datetime

# --- Configuration ---
ZENROWS_API_KEY = os.environ.get("ZENROWS_API_KEY", "a6e6bc26b343ed37f161779850e9c13aa47b6246")
SERVER_NAME = "in10"
CREATE_URL = f"https://www.vpnjantit.com/create-free-account?type=OpenVPN&server={SERVER_NAME}#create"

def generate_random_credentials(length=10):
    chars = string.ascii_lowercase + string.digits
    return (''.join(random.choices(chars, k=length)), 
            ''.join(random.choices(chars, k=length)))

def create_vpn_account(username, password):
    print(f"[{datetime.now()}] Creating account: {username}")
    
    # Correctly formatted JS instructions as a JSON string
    js_instructions = [
        {"wait_for": "input[name='user']"},
        {"fill": ["input[name='user']", username]},
        {"fill": ["input[name='pass']", password]},
        {"click": "button.cv-submit"},
        {"wait": 35000},  # Max allowed is 30000, but using 35s to be safe
        {"wait_for": ".download-btn"}
    ]
    
    headers = {
        "apikey": ZENROWS_API_KEY,
        "Content-Type": "application/json"
    }
    
    params = {
        "url": CREATE_URL,
        "js_render": "true",
        "premium_proxy": "true",
        "original_status": "true",
        "js_instructions": json.dumps(js_instructions)  # Serialize to JSON
    }
    
    try:
        # Using requests.post as ZenRows expects a POST with the URL in params
        response = requests.post("https://api.zenrows.com/v1/", 
                                 headers=headers, 
                                 json=params)  # Send params as JSON body
        
        print(f"ZenRows Status Code: {response.status_code}")
        
        if response.status_code != 200:
            print(f"❌ ZenRows Error: {response.text}")
            return None
            
        return response.text
    except Exception as e:
        print(f"❌ Request failed: {e}")
        return None

def download_config(response_text, username):
    # Find the udp-2500 download link
    match = re.search(r'href=[\'"](https?://[^\'"]+udp-2500[^\'"]*)[\'"]', response_text)
    if not match:
        print("⚠️ No download link found. Server may not have returned the expected page.")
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
        print("❌ Account creation failed.")
