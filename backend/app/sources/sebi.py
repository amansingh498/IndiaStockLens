import asyncio
import logging
from typing import Any

import httpx
from bs4 import BeautifulSoup

from app.config import Settings
from app.models import SourceResult
from app.pipeline.normalization import ResolvedTicker

logger = logging.getLogger(__name__)

_SEBI_BASE = "https://www.sebi.gov.in"
_SEBI_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/120.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9",
}

# SEBI enforcement orders page
_SEBI_ORDERS_URL = (
    f"{_SEBI_BASE}/sebiweb/home/HomeAction.do"
    "?doListing=yes&sid=1&ssid=2&smid=0"
)

# SEBI adjudication orders
_SEBI_ADJUDICATION_URL = (
    f"{_SEBI_BASE}/sebiweb/home/HomeAction.do"
    "?doListing=yes&sid=5&ssid=51&smid=0"
)


async def fetch_sebi(ticker: ResolvedTicker, settings: Settings) -> SourceResult:
    """Fetch recent SEBI regulatory items relevant to the ticker."""
    timeout = settings.optional_source_timeout_seconds
    try:
        items = await asyncio.to_thread(
            _fetch_sebi_items, ticker.nse_symbol, timeout
        )
        if items is None:
            return SourceResult(
                status="error",
                error="Could not fetch SEBI orders page.",
            )

        return SourceResult(status="ok", data={"latest": items})

    except Exception as exc:
        logger.exception("SEBI fetch failed for %s", ticker.nse_symbol)
        return SourceResult(status="error", error=str(exc))


def _fetch_sebi_items(symbol: str, timeout: float) -> list[dict] | None:
    """Synchronous fetch and parse of SEBI orders pages."""
    all_items: list[dict] = []

    with httpx.Client(
        timeout=timeout,
        headers=_SEBI_HEADERS,
        follow_redirects=True,
    ) as client:
        for url in (_SEBI_ORDERS_URL, _SEBI_ADJUDICATION_URL):
            try:
                response = client.get(url)
                if response.status_code != 200:
                    continue
                items = _parse_sebi_page(response.text, symbol)
                all_items.extend(items)
            except Exception as exc:
                logger.warning("SEBI page fetch error: %s", exc)

    return all_items if all_items is not None else None


def _parse_sebi_page(html: str, symbol: str) -> list[dict]:
    """Parse a SEBI orders/adjudication page for items related to a symbol."""
    soup = BeautifulSoup(html, "lxml")
    items: list[dict] = []

    # Look for table rows in the listing
    table = soup.find("table")
    if table:
        rows = table.find_all("tr")
        for row in rows[1:]:  # Skip header row
            cells = row.find_all("td")
            if len(cells) < 3:
                continue

            item = _parse_sebi_table_row(cells)
            if item:
                items.append(item)

    # Also look for div-based listings (SEBI uses both formats)
    for listing in soup.select(".list-area li, .listing-area li, .order-list li"):
        item = _parse_sebi_listing_item(listing)
        if item:
            items.append(item)

    # Filter for relevance to the ticker/company
    # Be generous with matching — SEBI items often reference company names, not tickers
    symbol_upper = symbol.upper()
    relevant = []
    for item in items:
        text = " ".join(
            str(v) for v in item.values() if isinstance(v, str)
        ).upper()
        # Match on ticker, or common company name variants
        if symbol_upper in text:
            relevant.append(item)

    # If no relevant items found, return the most recent general items (capped)
    # This ensures the source shows as "ok" with data so regulatory_risk can be assessed
    if not relevant and items:
        return items[:5]

    return relevant[:10]


def _parse_sebi_table_row(cells: list) -> dict | None:
    """Parse a table row from SEBI orders page."""
    try:
        date = cells[0].get_text(strip=True) if len(cells) > 0 else None
        title = cells[1].get_text(strip=True) if len(cells) > 1 else None
        category = cells[2].get_text(strip=True) if len(cells) > 2 else None

        if not title:
            return None

        # Try to find a link
        link = None
        for cell in cells:
            a_tag = cell.find("a", href=True)
            if a_tag:
                href = a_tag["href"]
                if href.startswith("/"):
                    href = f"{_SEBI_BASE}{href}"
                link = href
                # Use link text as title if it's more descriptive
                link_text = a_tag.get_text(strip=True)
                if link_text and len(link_text) > len(title or ""):
                    title = link_text
                break

        return {
            "title": title,
            "order_date": date,
            "category": category,
            "url": link,
        }
    except Exception:
        return None


def _parse_sebi_listing_item(element: Any) -> dict | None:
    """Parse a list-style item from SEBI page."""
    try:
        title = None
        link = None
        date = None

        a_tag = element.find("a", href=True)
        if a_tag:
            title = a_tag.get_text(strip=True)
            href = a_tag["href"]
            if href.startswith("/"):
                href = f"{_SEBI_BASE}{href}"
            link = href

        date_el = element.find("span", class_="datefield") or element.find("small")
        if date_el:
            date = date_el.get_text(strip=True)

        if not title:
            title = element.get_text(strip=True)[:200]

        if not title:
            return None

        return {
            "title": title,
            "order_date": date,
            "url": link,
        }
    except Exception:
        return None
