# B2B Asset Engine

A modular Python ETL pipeline powering a curated directory of AI tools for Real Estate, Construction, and Architecture teams.

Version 1 started as three flat scripts reading and writing directly to Airtable. That broke down quickly—timeouts lost progress, re-runs created duplicates, and searching "architecture" dumped software/cloud tools into a building-architecture directory.

Version 2 replaces that with a 7-file architecture and a local SQLite database sitting in the middle as a stateful control plane.

## How It Works

```text
FutureTools Search
       │
       ▼  (src/scraper.py)
  [ SCRAPED ]      ──▶ SQLite DB (WAL mode, URL & normalized name deduplication)
       │
       ▼  (src/enrich_web.py)
[ WEB_ENRICHED ]   ──▶ Headless HTTP redirect resolution (SSL fallback) + metadata extraction
       │
       ▼  (src/enrich_ai.py)
 [ AI_ENRICHED ]   ──▶ Gemini structured JSON + semantic relevance gatekeeper (IRRELEVANT filter)
       │
       ▼  (src/sync_airtable.py)
   [ SYNCED ]      ──▶ 10-record batch sync to Airtable CMS ──▶ Softr Live Directory
```

## Key Features
- **Stateful Pipeline (SQLite):** Decoupled stages with row-level state tracking (`SCRAPED` -> `WEB_ENRICHED` -> `AI_ENRICHED` -> `SYNCED` / `IRRELEVANT`) and retry counters so a single timeout doesn't crash the run.
- **Semantic Gatekeeper:** Filters out keyword-collision false positives (e.g., software/cloud architecture tools when querying building architecture) before syncing to Airtable.
- **Resilient API Layer:** Exponential backoff for LLM `429`/`503` errors, SSL fallback for broken target certs, paginated Airtable imports, and 10-record batch uploads.
- **Observability:** Structured console and rotating file logs (`logs/pipeline.log`).

## Project Structure

```text
b2b_asset_engine/
├── run_pipeline.py          # CLI entry point (--query, --category, --step, --bootstrap)
├── src/
│   ├── db.py                # SQLite schema, WAL mode, state transitions & retry tracking
│   ├── logger.py            # Console + rotating file logger
│   ├── scraper.py           # Discovery & multi-anchor deduplication
│   ├── enrich_web.py        # Redirect resolver, UTM stripper & metadata parser
│   ├── enrich_ai.py         # Gemini JSON parsing, retry logic & relevance check
│   └── sync_airtable.py     # Paginated bootstrap & 10-row batch Airtable sync
├── .env.example
└── requirements.txt
```

## Usage

```bash
pip install -r requirements.txt

# Run the full pipeline for a search query
python run_pipeline.py --query "architecture" --category "Architecture & Design"

# Run just one stage (useful for debugging)
python run_pipeline.py --step ai
```

## Roadmap
- Add `starting_price` and `integrations` (e.g., Procore, Revit, AutoCAD) columns for buyer-decision filtering.
- Move deduplication from a Python loop check to a SQLite `UNIQUE` index on a `normalized_name` column.
- Schedule weekly automated runs via GitHub Actions.