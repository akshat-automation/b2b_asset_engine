import argparse
from src.db import get_pipeline_stats, init_db
from src.enrich_ai import run_ai_enrichment
from src.enrich_web import run_web_enrichment
from src.logger import get_logger
from src.scraper import run_scraper
from src.sync_airtable import bootstrap_from_airtable, run_airtable_sync

logger = get_logger("main")


def main():
    parser = argparse.ArgumentParser(description="B2B Asset Engine ETL Pipeline")
    parser.add_argument("--query", default="real estate", help="FutureTools search query")
    parser.add_argument("--category", default="Real Estate Ops", help="Airtable category tag")
    parser.add_argument(
        "--bootstrap",
        action="store_true",
        help="Import existing Airtable records into SQLite before running",
    )
    parser.add_argument(
        "--step",
        choices=["all", "scrape", "web", "ai", "sync"],
        default="all",
        help="Run a specific stage or the full pipeline",
    )
    args = parser.parse_args()

    init_db()

    if args.bootstrap:
        bootstrap_from_airtable()

    if args.step in ("all", "scrape"):
        run_scraper(query=args.query, category=args.category)

    if args.step in ("all", "web"):
        run_web_enrichment()

    if args.step in ("all", "ai"):
        run_ai_enrichment()

    if args.step in ("all", "sync"):
        run_airtable_sync()

    stats = get_pipeline_stats()
    logger.info(f"Pipeline DB Summary: {stats}")


if __name__ == "__main__":
    main()