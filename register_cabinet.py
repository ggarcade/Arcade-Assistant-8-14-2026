
import os
import requests
import json

# Setup
SUPABASE_URL = os.environ.get("SUPABASE_URL", "https://zlkhsxacfyxsctqpvbsh.supabase.co")
API_KEY = os.environ.get("SUPABASE_ANON_KEY")
if not API_KEY:
    print("ERROR: SUPABASE_ANON_KEY environment variable not set.")
    print("Set it in your .env file or run: set SUPABASE_ANON_KEY=your_key_here")
    exit(1)
HEADERS = {
    "apikey": API_KEY,
    "Authorization": f"Bearer {API_KEY}",
    "Content-Type": "application/json",
    "Prefer": "return=minimal"
}

# Payload
payload = {
    "cabinet_id": "6d64c3d9-5797-46bd-a5d9-b68ab887a0a4",
    "name": "Street Fighter Cab (Basement)",
    "location": "Basement",
    "status": "online",
    "mac_address": "50-ED-3C-36-DD-45"
}

# Execution
print(f"Registering cabinet: {payload['name']} ({payload['cabinet_id']})...")
try:
    response = requests.post(
        f"{SUPABASE_URL}/rest/v1/cabinet",
        headers=HEADERS,
        json=payload
    )
    
    if response.status_code in [200, 201, 204]:
        print("✅ SUCCESS: Cabinet registered.")
    else:
        print(f"❌ FAILED: {response.status_code}")
        print(response.text)

except Exception as e:
    print(f"❌ EXCEPTION: {e}")
