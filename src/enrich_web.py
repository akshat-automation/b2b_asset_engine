import time
from urllib.parse import urljoin, urlsplit, urlunsplit
import requests
from bs4 import BeautifulSoup
from src.db import get_pending_for_web, mark_web_enriched, record_error
from src.logger import get_logger

logger = get_logger("enrich_web")

WEB_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
    )
}
PRICING_OPTIONS = {"Free", "Freemium", "Paid", "Free Trial", "Open Source"}


def clean_tracking_params(url: str) -> str:
    parts = urlsplit(url)
    return urlunsplit((parts.scheme, parts.netloc, parts.path, "", ""))


import urllib3
urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)


def resolve_redirect(go_url: str, max_hops: int = 4) -> str:
    current = go_url
    for _ in range(max_hops):
        try:
            res = requests.get(
                current, headers=WEB_HEADERS, allow_redirects=False, timeout=10
            )
        except requests.exceptions.SSLError:
            logger.warning(f"SSL verification failed for {current}, retrying with verify=False")
            res = requests.get(
                current,
                headers=WEB_HEADERS,
                allow_redirects=False,
                timeout=10,
                verify=False,
            )

        if res.status_code in (301, 302, 303, 307, 308) and "Location" in res.headers:
            current = urljoin(current, res.headers["Location"])
        else:
            break
    return clean_tracking_params(current)


def run_web_enrichment() -> int:
    pending = get_pending_for_web()
    logger.info(f"Tools pending web enrichment: {len(pending)}")
    processed = 0

    for row in pending:
        tool_id = row["id"]
        name = row["asset_name"]
        ft_url = row["ft_url"]

        try:
            page = requests.get(ft_url, headers=WEB_HEADERS, timeout=12)
            page.raise_for_status()
            soup = BeautifulSoup(page.text, "html.parser")

            real_url = ""
            for a in soup.find_all("a", href=True):
                if a["href"].startswith("/go/"):
                    go_url = f"https://www.futuretools.io{a['href']}"
                    real_url = resolve_redirect(go_url)
                    break

            clean_paras = []
            for p in soup.find_all("p"):
                text = p.get_text(" ", strip=True)
                if len(text) < 30:
                    continue
                low = text.lower()
                if "newsletter" in low or "futuretools.io" in low or "250,000+" in text:
                    continue
                clean_paras.append(text)

            hook = clean_paras[0] if len(clean_paras) > 0 else ""
            description = clean_paras[1] if len(clean_paras) > 1 else hook

            pricing = ""
            for tag in soup.find_all(["div", "span", "a"]):
                if tag.find():
                    continue
                text = tag.get_text(strip=True)
                if text in PRICING_OPTIONS:
                    pricing = text
                    break

            mark_web_enriched(
                tool_id=tool_id,
                direct_url=real_url or ft_url,
                hook=hook,
                description=description,
                pricing=pricing,
            )
            processed += 1
            logger.info(f"Web enriched [{name}] -> {real_url} | Pricing: {pricing or 'N/A'}")
            time.sleep(0.6)

        except Exception as e:
            logger.error(f"Web enrichment failed [{name}]: {e}")
            record_error(tool_id, str(e))

    return processed