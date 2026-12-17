import os
import time
import requests
from dotenv import load_dotenv
from src.db import get_pending_for_sync, mark_synced, upsert_from_airtable
from src.logger import get_logger

load_dotenv()
logger = get_logger("sync_airtable")

AIRTABLE_TOKEN = os.getenv("AIRTABLE_TOKEN")
BASE_ID = os.getenv("BASE_ID")
TABLE_NAME = "Tools"
AIRTABLE_URL = f"https://api.airtable.com/v0/{BASE_ID}/{TABLE_NAME}"
HEADERS = {
    "Authorization": f"Bearer {AIRTABLE_TOKEN}",
    "Content-Type": "application/json",
}


def bootstrap_from_airtable() -> int:
    """Pulls ALL existing Airtable records (with pagination) into SQLite once."""
    imported = 0
    offset = None

    while True:
        params = {"offset": offset} if offset else {}
        res = requests.get(AIRTABLE_URL, headers=HEADERS, params=params, timeout=15)
        res.raise_for_status()
        data = res.json()

        for rec in data.get("records", []):
            if upsert_from_airtable(rec):
                imported += 1

        offset = data.get("offset")
        if not offset:
            break
        time.sleep(0.25)

    logger.info(f"Airtable bootstrap complete | Imported into SQLite: {imported}")
    return imported


def build_airtable_fields(row) -> dict:
    fields = {
        "Asset Name": row["asset_name"],
        "Direct URL": row["direct_url"],
        "Category": row["category"],
        "Status": "Pending",
    }
    if row["one_line_hook"]:
        fields["One-Line Hook"] = row["one_line_hook"]
    if row["detailed_description"]:
        fields["Detailed Description"] = row["detailed_description"]
    if row["pricing_model"]:
        fields["Pricing Model"] = row["pricing_model"]
    if row["primary_use_case"]:
        fields["Primary Use-Case"] = row["primary_use_case"]
    if row["automation_level"]:
        fields["Automation Level"] = row["automation_level"]
    return fields


def run_airtable_sync() -> int:
    pending = get_pending_for_sync()
    logger.info(f"Records ready to sync to Airtable: {len(pending)}")
    total_synced = 0

    for i in range(0, len(pending), 10):
        batch = pending[i : i + 10]
        records_payload = [{"fields": build_airtable_fields(row)} for row in batch]

        res = requests.post(
            AIRTABLE_URL,
            headers=HEADERS,
            json={"records": records_payload, "typecast": True},
            timeout=20,
        )
        res.raise_for_status()

        created_records = res.json().get("records", [])
        updates = [
            (batch[idx]["id"], created_records[idx]["id"])
            for idx in range(len(created_records))
        ]
        mark_synced(updates)
        total_synced += len(updates)
        logger.info(f"Synced batch of {len(updates)} records to Airtable")
        time.sleep(0.3)

    return total_synced