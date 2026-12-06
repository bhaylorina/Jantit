import os
import re
import time
import random
import string
import subprocess
import requests
from datetime import datetime
from curl_cffi import requests as curl_requests

# --- Configuration ---
ZENROWS_API_KEY = os.environ.get("ZENROWS_API_KEY", "a6e6bc26b343ed37f161779850e9c13aa47b6246")
SERVER_NAME = "in10"  # Server name from the URL (e.g., 'in10')
BASE_URL = "https://www.vpnjantit.com"
CREATE_URL = f"{BASE_URL}/create-free-account?type=OpenVPN&server={SERVER_NAME}#create"
DOWNLOAD_URL = f"{BASE_URL}/download-openvpn.php?server={SERVER_NAME}"

def generate_random_credentials(length=10):
    """Generates a random username and password."""
    chars = string.ascii_lowercase + string.digits
    username = ''.join(random.choices(chars, k=length))
    password = ''.join(random.choices(chars, k=length))
    return username, password

def create_vpn_account(username, password):
    """Creates the VPN account via ZenRows with browser impersonation."""
    print(f"[{datetime.now()}] Creating account: {username}")
    
    payload = {"user": username, "pass": password}
    headers = {"Content-Type": "application/x-www-form-urlencoded"}
    
    # ZenRows API parameters
    params = {
        "apikey": ZENROWS_API_KEY,
        "url": CREATE_URL,
        "js_render": "true",
        "premium_proxy": "true",
        "original_status": "true",
        "method": "POST",
        "post_data": "&".join([f"{k}={v}" for k, v in payload.items()]),
        "custom_headers": "true",
        "headers": headers,
        "impersonate": "chrome"  # Helps bypass Cloudflare/bot checks
    }
    
    try:
        response = curl_requests.post("https://api.zenrows.com/v1/", params=params)
        return response.text
    except Exception as e:
        print(f"❌ Request failed: {e}")
        return None

def download_config(response_text, username):
    """Extracts and downloads the .ovpn file from the response HTML."""
    # Regex to find the download link for udp-2500.ovpn
    match = re.search(r'href=[\'"](https?://[^\'"]+udp-2500[^\'"]*)[\'"]', response_text)
    if not match:
        print("⚠️ No udp-2500 download link found in the response.")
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
    """Commits and pushes changes to the GitHub repository."""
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
    
    if html_response and "Success" in html_response:
        print(f"🎉 Account created successfully! Username: {user}")
        if download_config(html_response, user):
            push_to_github()
    else:
        print("❌ Account creation failed or success flag not found.")
