import os
import time
import requests
from bs4 import BeautifulSoup
from dotenv import load_dotenv

load_dotenv()

AIRTABLE_TOKEN = os.getenv("AIRTABLE_TOKEN")
BASE_ID = os.getenv("BASE_ID")
TABLE_NAME = "Tools"

URL = f"https://api.airtable.com/v0/{BASE_ID}/{TABLE_NAME}"
HEADERS = {
    "Authorization": f"Bearer {AIRTABLE_TOKEN}",
    "Content-Type": "application/json"
}
WEB_HEADERS = {"User-Agent": "Mozilla/5.0"}

# 1. Fetch existing records from Airtable
response = requests.get(URL, headers=HEADERS)
records = response.json().get("records", [])

# 2. Filter non-rejected records that still have FutureTools redirect URLs
to_enrich = []
for r in records:
    fields = r.get("fields", {})
    if fields.get("Status") != "Rejected" and "futuretools.io" in fields.get("Direct URL", ""):
        to_enrich.append({
            "id": r["id"],
            "name": fields.get("Asset Name"),
            "ft_url": fields.get("Direct URL")
        })

# 3. Iterate through pending records to resolve URLs and extract metadata
for sample in to_enrich:
    print("\nProcessing:", sample["name"])
    try:
        page = requests.get(sample["ft_url"], headers=WEB_HEADERS, timeout=10)
        soup = BeautifulSoup(page.text, "html.parser")

        # 4. Resolve redirect link to the direct product URL
        real_url = ""
        for a in soup.find_all("a", href=True):
            if a["href"].startswith("/go/"):
                go_url = "https://www.futuretools.io" + a["href"]
                redirect_res = requests.get(go_url, headers=WEB_HEADERS, allow_redirects=True, timeout=10)
                real_url = redirect_res.url.split("?")[0]
                break

        # 5. Extract one-line hook and detailed description
        clean_paras = []
        for p in soup.find_all("p"):
            text = p.text.strip()
            if len(text) < 30:
                continue
            if "newsletter" in text.lower() or "futuretools.io" in text.lower() or "250,000+" in text:
                continue
            clean_paras.append(text)

        hook = clean_paras[0] if len(clean_paras) > 0 else ""
        description = clean_paras[1] if len(clean_paras) > 1 else ""

        # 6. Extract pricing model
        pricing = ""
        pricing_options = ["Free", "Freemium", "Paid", "Free Trial", "Open Source"]
        for tag in soup.find_all(["div", "p", "a", "span"]):
            text = tag.text.strip()
            if text in pricing_options:
                pricing = text
                break

        # 7. Update Airtable record via PATCH
        update_data = {}
        if real_url:
            update_data["Direct URL"] = real_url
        if hook:
            update_data["One-Line Hook"] = hook
        if description:
            update_data["Detailed Description"] = description
        if pricing:
            update_data["Pricing Model"] = pricing

        patch_url = f"{URL}/{sample['id']}"
        payload = {"fields": update_data, "typecast": True}
        patch_res = requests.patch(patch_url, headers=HEADERS, json=payload)
        print(f"Done: {patch_res.status_code} | {real_url} | {pricing}")

        time.sleep(0.5)

    except Exception as e:
        print(f"Error on {sample['name']}: {e}")