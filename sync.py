import os
import sys
import json
import requests
import re
import random
from pyairtable import Api
from dotenv import load_dotenv
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo
import urllib.parse
import time

def get_watered_announcement(count):
    """Generate a rotating playful announcement for watered plants."""
    plant_word = "plant" if count == 1 else "plants"
    verb = "is" if count == 1 else "are"
    messages = [
        f"All done! {count} thirsty {plant_word} got their drink. Your indoor jungle thanks you!",
        f"Splash! {count} {plant_word} watered and happy. Green thumbs up!",
        f"Hydration complete! {count} {plant_word} marked as watered. Looking fresh!",
        f"Boom! {count} {plant_word} {verb} fully hydrated and living their best life.",
        f"All set! Gave {count} {plant_word} some love. Your screen will be updated shortly.",
        f"Mission accomplished! {count} {plant_word} refreshed and thriving.",
    ]
    return random.choice(messages)

def get_no_plants_announcement():
    """Generate a rotating playful announcement when no plants need watering."""
    messages = [
        "All clear! Your plants are already happy and hydrated. No thirsty leaves in sight!",
        "Nothing to water right now! Your leafy friends are all good to go.",
        "All good! All your plants are quenched. Sit back and enjoy the fresh air!",
        "False alarm! No plants need watering today. Great job keeping up with them!",
        "Zero thirsty plants found! Your indoor jungle is fully satisfied.",
    ]
    return random.choice(messages)

def get_wrong_screen_announcement():
    """Generate a rotating announcement when wrong screen is active."""
    messages = [
        "Oops! Looks like the plant dashboard isn't on your screen. Switch to it and try again!",
        "Hold on! I can only water plants when the plant dashboard is on your display.",
        "Hey there! Please switch your screen to the plant dashboard first.",
    ]
    return random.choice(messages)

def download_image(url, save_path):
    """Download an image from a URL and save it locally."""
    try:
        headers = {'User-Agent': 'TRMNL-Water-Me-Please/1.0'}
        response = requests.get(url, headers=headers, stream=True, timeout=10)
        if response.status_code == 200:
            with open(save_path, 'wb') as f:
                for chunk in response.iter_content(1024):
                    f.write(chunk)
            return True
    except Exception as e:
        print(f"Error downloading image {url}: {e}")
    return False

def parse_frequency(freq_str):
    """Smart parse frequency strings like '7 days', '1 week', '14'"""
    if not freq_str:
        return None
    
    freq_str = str(freq_str).lower().strip()
    
    # Try to find a number
    match = re.search(r'(\d+)', freq_str)
    if not match:
        return None
    
    val = int(match.group(1))
    
    if 'week' in freq_str:
        return val * 7
    elif 'month' in freq_str:
        return val * 30 # Simple approximation
    else:
        return val # Default to days

def get_plant_image(plant_name):
    """Fetch a thumbnail image of the plant from Wikipedia API.
    Returns None gracefully if no image is found."""
    try:
        time.sleep(1) # Be nice to Wikipedia API
        headers = {'User-Agent': 'TRMNL-Water-Me-Please/1.0'}
        # Search for the page title first
        encoded_name = urllib.parse.quote(f"{plant_name} plant")
        search_url = f"https://en.wikipedia.org/w/api.php?action=query&list=search&srsearch={encoded_name}&utf8=&format=json"
        response = requests.get(search_url, headers=headers, timeout=10)
        
        if response.status_code != 200 or not response.text.strip():
            print(f"  ℹ️  No Wikipedia result for '{plant_name}' (no response)")
            return None
        
        data = response.json()
        
        if not data.get('query', {}).get('search'):
            print(f"  ℹ️  No Wikipedia result for '{plant_name}'")
            return None
            
        title = data['query']['search'][0]['title']
        
        # Get the main image for the title
        encoded_title = urllib.parse.quote(title)
        image_url = f"https://en.wikipedia.org/w/api.php?action=query&titles={encoded_title}&prop=pageimages&format=json&pithumbsize=500"
        response = requests.get(image_url, headers=headers, timeout=10)
        
        if response.status_code != 200 or not response.text.strip():
            return None
        
        data = response.json()
        
        pages = data.get('query', {}).get('pages', {})
        for page_id in pages:
            if 'thumbnail' in pages[page_id]:
                return pages[page_id]['thumbnail']['source']
        
        print(f"  ℹ️  No image found on Wikipedia for '{plant_name}'")
    except (ValueError, KeyError):
        # JSON decode errors or missing keys — plant simply has no Wikipedia image
        print(f"  ℹ️  Could not parse Wikipedia response for '{plant_name}' (skipping)")
    except requests.exceptions.RequestException:
        # Network timeout or connection error
        print(f"  ℹ️  Wikipedia lookup timed out for '{plant_name}' (skipping)")
    except Exception as e:
        print(f"  ℹ️  Unexpected issue looking up '{plant_name}': {e}")
        
    return None

# Load environment variables from .env file
load_dotenv()

# Configuration
AIRTABLE_API_KEY = os.getenv("AIRTABLE_API_KEY")
AIRTABLE_BASE_ID = os.getenv("AIRTABLE_BASE_ID")
AIRTABLE_TABLE_NAME = os.getenv("AIRTABLE_TABLE_NAME")
TRMNL_WEBHOOK_URL = os.getenv("TRMNL_WEBHOOK_URL")
TRMNL_DEVICE_API_KEY = os.getenv("TRMNL_DEVICE_API_KEY")

TRMNL_PLUGIN_ID = os.getenv("TRMNL_PLUGIN_ID", "").strip()
VOICEMONKEY_TOKEN = os.getenv("VOICEMONKEY_TOKEN")
VOICEMONKEY_DEVICE = os.getenv("VOICEMONKEY_DEVICE")
TIMEZONE = os.getenv("TIMEZONE", "America/New_York").strip() or "America/New_York"
LOCAL_TZ = ZoneInfo(TIMEZONE)
ASSET_BRANCH = os.getenv("ASSET_BRANCH", "main").strip() or "main"

def get_local_now():
    """Return the current timezone-aware datetime in the configured local timezone."""
    return datetime.now(LOCAL_TZ)

def parse_airtable_timestamp_to_local_date(raw_ts):
    """Convert an Airtable ISO 8601 UTC timestamp (or YYYY-MM-DD string) to local YYYY-MM-DD."""
    if not raw_ts:
        return get_local_now().strftime("%Y-%m-%d")
    raw_str = str(raw_ts).strip()
    if "T" in raw_str:
        try:
            normalized = raw_str[:-1] + "+00:00" if raw_str.endswith("Z") else raw_str
            dt = datetime.fromisoformat(normalized)
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            return dt.astimezone(LOCAL_TZ).strftime("%Y-%m-%d")
        except ValueError:
            pass
    return raw_str[:10]

def send_voicemonkey_announcement(speech_text):
    """Send a dynamic TTS announcement to VoiceMonkey (supports SSML tags)."""
    if not VOICEMONKEY_TOKEN or not VOICEMONKEY_DEVICE:
        print("  ℹ️  VoiceMonkey token or device not configured. Skipping announcement.")
        return
    try:
        url = "https://api-v3.voicemonkey.io/announce"
        payload = {
            "token": VOICEMONKEY_TOKEN,
            "device": VOICEMONKEY_DEVICE,
            "speech": speech_text
        }

        headers = {
            "Authorization": f"Bearer {VOICEMONKEY_TOKEN}",
            "Content-Type": "application/json"
        }
        response = requests.post(url, json=payload, headers=headers, timeout=5)
        if response.status_code in [200, 201, 204]:
            print(f"  ✅ VoiceMonkey announcement sent: '{speech_text}'")
        else:
            print(f"  ⚠️ VoiceMonkey announcement failed: HTTP {response.status_code} - {response.text}")
    except Exception as e:
        print(f"  ⚠️ Error sending VoiceMonkey announcement: {e}")

def is_plant_plugin_active():
    """Verify if the Plant Watering plugin is currently displayed on TRMNL screen.
    
    Checks multiple fields from the TRMNL API response to be resilient against
    screen rotation timing (the screen may rotate during GitHub Actions bootup).
    """
    if not TRMNL_DEVICE_API_KEY:
        # If device API key is not configured, skip screen check safely
        return True
        
    try:
        url = "https://trmnl.com/api/display/current"
        headers = {"access-token": TRMNL_DEVICE_API_KEY}
        response = requests.get(url, headers=headers, timeout=10)
        if response.status_code == 200:
            data = response.json()
            
            # Log the full API response for debugging
            print(f"  📡 TRMNL API Response: {json.dumps(data, indent=2)}")
            
            # Collect all identifiable fields to check against
            image_name = data.get("filename") or data.get("image_name") or ""
            image_url = data.get("image_url") or ""
            plugin_uuid = data.get("plugin_uuid") or ""
            
            # Combine all identifiers into one searchable string
            all_identifiers = f"{image_name} {image_url} {plugin_uuid}".lower()
            
            # 1. Strict match if TRMNL_PLUGIN_ID secret is explicitly provided (for multi-plugin devices)
            if TRMNL_PLUGIN_ID:
                if TRMNL_PLUGIN_ID.lower() in all_identifiers:
                    print(f"  ✅ Screen Context Verified: Plugin ID '{TRMNL_PLUGIN_ID}' found in active display.")
                    return True
                else:
                    print(f"  ℹ️  Screen Context Check: Plugin ID '{TRMNL_PLUGIN_ID}' NOT found in active display. Skipping button action.")
                    return False
            
            # 2. Fallback match for single-plugin devices (e.g. TRMNL Black / DEV): match any 'plugin-' or 'custom-'
            if "plugin-" in all_identifiers or "custom-" in all_identifiers or "water" in all_identifiers:
                print(f"  ✅ Screen Context Verified: Active screen '{image_name}' is a valid Custom Plugin screen.")
                return True
            else:
                print(f"  ℹ️  Screen Context Check: Active screen '{image_name}' is NOT a custom/plant plugin. Skipping button action.")
                return False
        else:
            print(f"  ⚠️ Could not query TRMNL device state (HTTP {response.status_code}). Proceeding safely.")
            return True
    except Exception as e:
        print(f"  ⚠️ Error checking TRMNL device screen state: {e}. Proceeding safely.")
        return True

def send_trmnl_payload(payload):
    """Send the prepared merge_variables payload to the TRMNL webhook."""
    items = payload.get("merge_variables", {}).get("items", [])
    print(f"\nPayload Size: {len(json.dumps(payload))} bytes (Limit: 2048)")
    print(f"Sending payload to TRMNL Webhook (contains {len(items)} plants)...")

    if not TRMNL_WEBHOOK_URL or "your_uuid_here" in TRMNL_WEBHOOK_URL:
        if os.getenv("GITHUB_ACTIONS") == "true":
            print("\nError: TRMNL_WEBHOOK_URL is not configured in GitHub Actions.")
            sys.exit(1)
        print("\nSkipping TRMNL Webhook since TRMNL_WEBHOOK_URL is not configured.")
        return

    try:
        response = requests.post(
            TRMNL_WEBHOOK_URL,
            json=payload,
            headers={"Content-Type": "application/json"},
            timeout=15
        )
        response.raise_for_status()
        print("Successfully updated TRMNL plugin!")
    except requests.exceptions.RequestException as e:
        resp = getattr(e, "response", None)
        if resp is not None:
            print(f"Failed to update TRMNL plugin. Error: {e} | Status: {resp.status_code} | Response: {resp.text}")
        else:
            print(f"Failed to update TRMNL plugin. Error: {e}")
        sys.exit(1)

def _get_cli_arg_value(flag):
    """Return the value immediately following a CLI flag, or None if not present."""
    if flag not in sys.argv:
        return None
    idx = sys.argv.index(flag)
    if idx + 1 >= len(sys.argv):
        print(f"Error: Missing file path argument after {flag}.")
        sys.exit(1)
    return sys.argv[idx + 1]

def main():
    send_payload_path = _get_cli_arg_value("--send-payload")
    if send_payload_path:
        try:
            with open(send_payload_path, "r", encoding="utf-8") as f:
                payload = json.load(f)
        except Exception as e:
            print(f"Error: Failed to load payload from '{send_payload_path}': {e}")
            sys.exit(1)
        send_trmnl_payload(payload)
        return

    prepare_only_path = _get_cli_arg_value("--prepare-only")

    # 0. Check for CLI arguments or environment variables
    is_flic_trigger = (
        "--water-all" in sys.argv
        or os.getenv("TRIGGER_TYPE") == "flic"
        or os.getenv("EVENT_TYPE") in ["flic_water_all", "flic_water_all_dev"]
        or os.getenv("WATER_ALL") == "true"
    )

    # 1. Validate configuration
    if not all([AIRTABLE_API_KEY, AIRTABLE_BASE_ID, AIRTABLE_TABLE_NAME]):
        print("Error: Missing required Airtable environment variables. Please check your .env file.")
        sys.exit(1)

    print(f"Fetching data from Airtable base '{AIRTABLE_BASE_ID}', table '{AIRTABLE_TABLE_NAME}'...")

    # 2. Fetch data from Airtable
    # Ensure assets directory exists
    assets_dir = "assets"
    if not os.path.exists(assets_dir):
        os.makedirs(assets_dir)

    api = Api(AIRTABLE_API_KEY)
    table = api.table(AIRTABLE_BASE_ID, AIRTABLE_TABLE_NAME)
    
    try:
        records = table.all()
    except Exception as e:
        print(f"Failed to fetch from Airtable: {e}")
        sys.exit(1)

    # --- Flic Trigger: Mark all currently due plants as watered ---
    if is_flic_trigger:
        screen_already_verified = os.getenv("SCREEN_VERIFIED", "").strip().lower() == "true"
        if screen_already_verified:
            print("⚡ Flic Button Trigger Detected:")
            print("✅ Screen context already verified by Cloudflare Worker; skipping redundant TRMNL check.")
            is_active = True
        else:
            print("⚡ Flic Button Trigger Detected: Checking screen context...")
            is_active = is_plant_plugin_active()

        if not is_active:
            print("ℹ️ Button press ignored because Plant Dashboard is not currently on the TRMNL screen.")
            send_voicemonkey_announcement(get_wrong_screen_announcement())
        else:
            print("Processing 'Water All Due Plants'...")
            flic_updates = []
            now_local = get_local_now()
            today_str = now_local.strftime("%Y-%m-%d")
            today_date = now_local.date()

            for record in records:
                fields = record.get("fields", {})
                next_watering = fields.get("Next Watering Date", "N/A")
                is_due = False
                if next_watering != "N/A":
                    try:
                        next_dt = datetime.strptime(next_watering, "%Y-%m-%d").date()
                        if (next_dt - today_date).days <= 0:
                            is_due = True
                    except ValueError:
                        pass

                if is_due:
                    plant_name = fields.get("Plant Name", "Unknown")
                    print(f"  -> Marking due plant as watered: {plant_name}")
                    freq_str = fields.get("Frequency")
                    days = parse_frequency(freq_str) or 7 # Default to 7 days if frequency unspecified

                    next_dt = today_date + timedelta(days=days)
                    flic_updates.append({
                        "id": record["id"],
                        "fields": {
                            "Last Watered": today_str,
                            "Next Watering Date": next_dt.strftime("%Y-%m-%d"),
                            "Watered ?": False
                        }
                    })

            if flic_updates:
                print(f"Batch updating {len(flic_updates)} due plants in Airtable...")
                try:
                    table.batch_update(flic_updates)
                    # Re-fetch records to reflect updates for TRMNL rendering
                    records = table.all()
                    print("✅ Successfully marked all due plants as watered in Airtable!")
                    send_voicemonkey_announcement(get_watered_announcement(len(flic_updates)))
                except Exception as e:
                    print(f"Failed to update Airtable for Flic trigger: {e}")
                    sys.exit(1)
            else:
                print("ℹ️  No plants currently due for watering. Duplicate press ignored safely.")
                send_voicemonkey_announcement(get_no_plants_announcement())

    # --- Maintenance: Handle manual "Watered ?" Checkboxes ---
    updates = []
    for record in records:
        fields = record.get("fields", {})
        if fields.get("Watered ?") is True:
            plant_name = fields.get("Plant Name", "Unknown")
            print(f"Maintenance: {plant_name} marked as watered. Updating dates...")
            
            # 1. Determine the "Last Watered" date
            # Use the hidden modified date if available, else today (in local timezone)
            raw_hidden_date = fields.get("Watered Date Hidden")
            new_last_watered = parse_airtable_timestamp_to_local_date(raw_hidden_date)
            
            # 2. Calculate "Next Watering Date"
            freq_str = fields.get("Frequency")
            days = parse_frequency(freq_str)
            
            update_fields = {
                "Last Watered": new_last_watered,
                "Watered ?": False
            }
            
            if days:
                last_dt = datetime.strptime(new_last_watered, "%Y-%m-%d")
                next_dt = last_dt + timedelta(days=days)
                update_fields["Next Watering Date"] = next_dt.strftime("%Y-%m-%d")
            
            updates.append({
                "id": record["id"],
                "fields": update_fields
            })
            
    if updates:
        print(f"Batch updating {len(updates)} records in Airtable...")
        try:
            table.batch_update(updates)
            # Re-fetch records to reflect updates for TRMNL rendering
            records = table.all()
        except Exception as e:
            print(f"Failed to update Airtable maintenance: {e}")
            sys.exit(1)

    # 3. Transform the data for TRMNL
    # (Customize this logic based on your specific Airtable columns)
    items = []
    today = get_local_now().date()
    for record in records:
        fields = record.get("fields", {})
        
        # Extract plant watering data
        plant_name = fields.get("Plant Name", "Unknown")
        next_watering = fields.get("Next Watering Date", "N/A")
        plant_pic = fields.get("Plant Pic") or fields.get("Plant pic")
        
        # Calculate if due today or overdue (missed watering)
        is_starving = False
        if next_watering != "N/A":
            try:
                # Assuming YYYY-MM-DD format from Airtable
                next_date = datetime.strptime(next_watering, "%Y-%m-%d").date()
                if (next_date - today).days <= 0:
                    is_starving = True
            except ValueError:
                pass
        
        if is_starving:
            # Fetch plant image ONLY for thirsty plants: 1. Airtable, 2. Wikipedia, 3. None
            remote_url = None
            if plant_pic and isinstance(plant_pic, list) and len(plant_pic) > 0:
                remote_url = plant_pic[0].get("url")
                
            if not remote_url and plant_name != "Unknown":
                remote_url = get_plant_image(plant_name)

            # Local Image Hosting Logic (Always refresh to ensure latest photo from Airtable)
            image_url = None
            if remote_url:
                record_id = record.get("id", "unknown")
                local_filename = f"{record_id}.jpg"
                local_path = os.path.join(assets_dir, local_filename)
                
                # Always download and overwrite to ensure we have the latest user photo
                if download_image(remote_url, local_path):
                    # Use raw GitHub URL for the final payload
                    image_url = f"https://raw.githubusercontent.com/damiththa/water-me-please/{ASSET_BRANCH}/assets/{local_filename}"

            # Build minified item for TRMNL
            formatted_date = "N/A"
            is_overdue = False
            if next_watering != "N/A":
                try:
                    d = datetime.strptime(next_watering, "%Y-%m-%d")
                    formatted_date = f"{d.month}/{d.day}"
                    is_overdue = d.date() < today
                except ValueError:
                    formatted_date = next_watering[-5:].replace("-", "/")

            item_data = {
                "n": plant_name[:20],  # n = name (increased from 14 to 20)
                "x": formatted_date,   # x = next watering date
                "i": image_url,        # i = image_url
                "_raw_date": next_watering # Temp sorting key
            }
            if is_overdue:
                item_data["o"] = True  # o = overdue flag
            items.append(item_data)
        
    # Sort items by oldest next_watering date first
    items.sort(key=lambda x: x.get("_raw_date", "9999-12-31"))
    
    # Remove the temporary sort key and limit to 8 items since TRMNL shows max 8
    for item in items:
        item.pop("_raw_date", None)
    items = items[:8]
    
    # 4. Final Payload
    payload = {"merge_variables": {"items": items}}

    if prepare_only_path:
        try:
            with open(prepare_only_path, "w", encoding="utf-8") as f:
                json.dump(payload, f)
        except Exception as e:
            print(f"Error: Failed to write payload to '{prepare_only_path}': {e}")
            sys.exit(1)
        print(f"\nPrepared TRMNL payload ({len(json.dumps(payload))} bytes, {len(items)} plants) saved to {prepare_only_path}")
        return

    send_trmnl_payload(payload)

if __name__ == "__main__":
    main()

