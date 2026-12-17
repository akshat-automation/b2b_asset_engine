from urllib.parse import quote_plus
import requests
from bs4 import BeautifulSoup
from src.db import insert_scraped_tool
from src.logger import get_logger

logger = get_logger("scraper")

WEB_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
    )
}


def run_scraper(query: str = "real estate", category: str = "Real Estate Ops") -> int:
    search_url = f"https://www.futuretools.io/?search={quote_plus(query)}"
    logger.info(f"Fetching search page: {search_url}")

    res = requests.get(search_url, headers=WEB_HEADERS, timeout=15)
    res.raise_for_status()

    soup = BeautifulSoup(res.text, "html.parser")

    candidates = {}
    for link in soup.find_all("a", href=True):
        href = link["href"].strip()
        if not href.startswith("/tools/"):
            continue

        full_url = f"https://www.futuretools.io{href.split('?')[0]}"
        raw_text = link.get_text(" ", strip=True).replace("View", "").strip()

        if full_url not in candidates or len(raw_text) > len(candidates[full_url]):
            candidates[full_url] = raw_text

    inserted = 0
    for ft_url, name in candidates.items():
        if len(name) < 2:
            logger.warning(f"Skipping empty anchor text for {ft_url}")
            continue

        if insert_scraped_tool(name, ft_url, category):
            inserted += 1
            logger.info(f"New tool queued: {name} -> {ft_url}")

    logger.info(
        f"Scrape complete | Found: {len(candidates)} | New inserted: {inserted}"
    )
    return inserted