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

# 1. Fetch existing tool names from Airtable (normalized to lowercase)
response = requests.get(URL, headers=HEADERS)
records = response.json().get("records", [])

existing_names = set()
for r in records:
    name = r.get("fields", {}).get("Asset Name", "")
    if name:
        existing_names.add(name.strip().lower())

# 2. Scrape Real Estate AI tools from FutureTools
url = "https://www.futuretools.io/?search=real+estate"
headers = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
}

response = requests.get(url, headers=headers)
print("Status Code:", response.status_code)

soup = BeautifulSoup(response.text, "html.parser")
scraped_tools = []

for link in soup.find_all("a", href=True):
    if "/tools/" in link["href"]:
        name = link.text.replace("View", "").strip()
        full_url = "https://www.futuretools.io" + link["href"]
        tool_dict = {
            "Asset Name": name,
            "Direct URL": full_url,
            "Category": "Real Estate Ops",
            "Status": "Pending"
        }
        scraped_tools.append(tool_dict)

# 3. Deduplicate and upload new records to Airtable
for tool in scraped_tools:
    clean_name = tool["Asset Name"].strip().lower()
    if clean_name in existing_names:
        print("Skipping:", tool["Asset Name"])
        continue

    payload = {"fields": tool, "typecast": True}
    post_response = requests.post(URL, headers=HEADERS, json=payload)
    print("Uploaded:", tool["Asset Name"], post_response.status_code)

    existing_names.add(clean_name)
    time.sleep(0.25)