# B2B Real Estate & Construction AI Directory — 3-Stage ETL & LLM Pipeline

An automated, zero-cost data pipeline that scrapes, cleans, and enriches B2B Real Estate and Construction AI tools into a live, searchable directory.

🔗 **Live Directory:** [View Live App](https://buildtech-tools.softr.app/)

## Architecture

```text
FutureTools.io ──► Stage 1: scraper.py (Extract + Deduplicate)
                        │
                        ▼
                   Airtable DB ◄── Stage 2: enrich.py (URL Redirect Resolution & Metadata)
                        │
                        ▼
                   Gemini API  ──► Stage 3: ai_enrich.py (Structured JSON Categorization)
                        │
                        ▼
                   Softr App (Live Frontend)
```

## Pipeline Stages
1. **`scraper.py` (Extraction & Deduplication):** Scrapes tool listings using `BeautifulSoup`, checks existing Airtable records via `Asset Name` to prevent duplicates, and pushes new entries.
2. **`enrich.py` (URL Cleaning & Metadata):** Resolves redirect/affiliate links to direct product URLs and populates pricing and descriptions.
3. **`ai_enrich.py` (LLM Enrichment):** Filters unenriched, non-rejected records and calls the Google Gemini API (`gemini-3.5-flash-lite`) with strict JSON schema output (`responseMimeType: application/json`) to generate `Primary Use-Case` and `Automation Level` (`Fully Automated`, `No-Code`, `Semi-Automated`), with built-in rate-limit handling.

## Tech Stack
- **Language:** Python 3
- **Libraries:** `requests`, `BeautifulSoup4`, `python-dotenv`
- **LLM:** Google Gemini API (`gemini-3.5-flash-lite`)
- **Database & Frontend:** Airtable REST API + Softr

## Setup & Usage
```bash
git clone https://github.com/akshat-automation/b2b_asset_engine.git
cd b2b_asset_engine
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
```
Copy `.env.example` to `.env`, add your API keys, and run the pipeline sequentially:
```bash
python scraper.py
python enrich.py
python ai_enrich.py
```
