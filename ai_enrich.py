import os
import json
import time
import requests
from dotenv import load_dotenv

load_dotenv()

AIRTABLE_TOKEN = os.getenv("AIRTABLE_TOKEN")
BASE_ID = os.getenv("BASE_ID")
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")
TABLE_NAME = "Tools"

AIRTABLE_URL = f"https://api.airtable.com/v0/{BASE_ID}/{TABLE_NAME}"
AIRTABLE_HEADERS = {
    "Authorization": f"Bearer {AIRTABLE_TOKEN}",
    "Content-Type": "application/json"
}

GEMINI_URL = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-3.5-flash-lite:generateContent?key={GEMINI_API_KEY}"

# 1. Airtable se wahi records pull karo jahan Primary Use-Case khali hai
response = requests.get(AIRTABLE_URL, headers=AIRTABLE_HEADERS)
records = response.json().get("records", [])

to_enrich = []
for r in records:
    fields = r.get("fields", {})
    if (
        fields.get("Status") != "Rejected"
        and not fields.get("Primary Use-Case")
        and fields.get("Detailed Description")
    ):
        to_enrich.append({
            "id": r["id"],
            "name": fields.get("Asset Name"),
            "desc": fields.get("Detailed Description")
        })

print(f"Total records needing AI enrichment: {len(to_enrich)}\n")

# 2. Pehle sirf 1 record par test karo (baad mein [:1] hata dena)
for item in to_enrich:
    print("Processing:", item["name"])

    prompt = f"""
    Analyze this B2B Real Estate / Construction AI tool and return ONLY a JSON object with 2 keys:
    1. "primary_use_case": Who uses it and for what (max 8-12 words, e.g., "Real estate agents automating virtual property staging").
    2. "automation_level": Choose strictly ONE from ["Fully Automated", "No-Code", "Semi-Automated"].

    Tool Name: {item['name']}
    Description: {item['desc']}
    """

    gemini_payload = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {"responseMimeType": "application/json"}
    }

    try:
        # 3. Gemini API ko call karo
        ai_res = requests.post(GEMINI_URL, json=gemini_payload, timeout=30)
        ai_text = ai_res.json()["candidates"][0]["content"]["parts"][0]["text"]
        ai_data = json.loads(ai_text)

        use_case = ai_data.get("primary_use_case", "")
        auto_level = ai_data.get("automation_level", "")

        print("  -> Use-Case:", use_case)
        print("  -> Automation Level:", auto_level)

        # 4. Airtable mein PATCH karo
        patch_url = f"{AIRTABLE_URL}/{item['id']}"
        patch_payload = {
            "fields": {
                "Primary Use-Case": use_case,
                "Automation Level": auto_level
            },
            "typecast": True
        }

        patch_res = requests.patch(patch_url, headers=AIRTABLE_HEADERS, json=patch_payload)
        print("  -> Airtable Status:", patch_res.status_code)

        # Free tier rate-limit se bachne ke liye 4 second ka gap
        time.sleep(4)

    except Exception as e:
        print(f"  -> Error on {item['name']}: {e}")