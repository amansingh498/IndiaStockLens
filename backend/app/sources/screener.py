import asyncio
import logging
import re
from typing import Any

import httpx
from bs4 import BeautifulSoup

from app.config import Settings
from app.models import SourceResult
from app.pipeline.normalization import ResolvedTicker

logger = logging.getLogger(__name__)

_SCREENER_BASE = "https://www.screener.in"
_SCREENER_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/120.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9",
}


async def fetch_screener(ticker: ResolvedTicker, settings: Settings) -> SourceResult:
    """Fetch company overview and quarterly data from Screener.in."""
    timeout = settings.optional_source_timeout_seconds
    try:
        html = await asyncio.to_thread(
            _fetch_screener_html, ticker.nse_symbol, timeout
        )
        if not html:
            return SourceResult(status="error", error="Screener returned empty response.")

        overview = _parse_overview(html)
        quarterly = _parse_quarterly(html)

        data: dict[str, Any] = {}
        if overview:
            data["overview"] = overview
        if quarterly:
            data["quarterly"] = quarterly

        if not data:
            return SourceResult(
                status="error",
                error="Could not parse any data from Screener page.",
            )

        return SourceResult(status="ok", data=data)

    except httpx.HTTPStatusError as exc:
        if exc.response.status_code == 404:
            return SourceResult(status="error", error=f"Screener: {ticker.nse_symbol} not found.")
        logger.exception("Screener fetch failed for %s", ticker.nse_symbol)
        return SourceResult(status="error", error=str(exc))
    except Exception as exc:
        logger.exception("Screener fetch failed for %s", ticker.nse_symbol)
        return SourceResult(status="error", error=str(exc))


def _fetch_screener_html(symbol: str, timeout: float) -> str:
    """Synchronous HTTP fetch of the Screener company page."""
    with httpx.Client(
        timeout=timeout,
        headers=_SCREENER_HEADERS,
        follow_redirects=True,
    ) as client:
        # Try consolidated first, fall back to standalone
        for suffix in ("/consolidated/", "/"):
            url = f"{_SCREENER_BASE}/company/{symbol}{suffix}"
            response = client.get(url)
            if response.status_code == 200:
                return response.text
            if response.status_code != 404:
                response.raise_for_status()

        return ""


def _parse_overview(html: str) -> dict:
    """Extract company overview data from the Screener page."""
    soup = BeautifulSoup(html, "lxml")
    data: dict[str, Any] = {}

    # Company name
    name_tag = soup.select_one("h1.margin-0")
    if name_tag:
        data["name"] = name_tag.get_text(strip=True)

    # Key ratios from the top "company-ratios" list
    ratios_section = soup.select_one("#top-ratios") or soup.select_one(".company-ratios")
    if ratios_section:
        for li in ratios_section.select("li"):
            name_el = li.select_one(".name")
            value_el = li.select_one(".number") or li.select_one(".value")
            if not name_el or not value_el:
                continue
            label = name_el.get_text(strip=True).lower()
            raw_value = value_el.get_text(strip=True).replace(",", "").replace("₹", "").strip()

            if "market cap" in label:
                data["market_cap"] = _parse_number(raw_value)
            elif "stock p/e" in label or "price to earning" in label:
                data["pe"] = _parse_number(raw_value)
            elif "book value" in label:
                data["book_value"] = _parse_number(raw_value)
            elif "promoter" in label and "holding" in label:
                data["promoter_holding"] = _parse_number(raw_value)
            elif "roce" in label:
                data["roce"] = _parse_number(raw_value)
            elif "roe" in label:
                data["roe"] = _parse_number(raw_value)
            elif "current price" in label:
                data["current_price"] = _parse_number(raw_value)

    # Sector from the company info section
    for a_tag in soup.select("a[href*='/sector/']"):
        sector_text = a_tag.get_text(strip=True)
        if sector_text:
            data["sector"] = sector_text
            break

    return data


def _parse_quarterly(html: str) -> list[dict]:
    """Extract quarterly financial results from the Screener page."""
    soup = BeautifulSoup(html, "lxml")
    results: list[dict] = []

    # Find the quarters section
    quarters_section = soup.find("section", id="quarters")
    if not quarters_section:
        return results

    table = quarters_section.find("table")
    if not table:
        return results

    # Parse the table header for quarter names
    thead = table.find("thead")
    if not thead:
        return results

    headers = [th.get_text(strip=True) for th in thead.find_all("th")]
    if len(headers) < 2:
        return results

    # Parse data rows
    tbody = table.find("tbody")
    if not tbody:
        return results

    row_data: dict[str, list[str]] = {}
    for tr in tbody.find_all("tr"):
        cells = tr.find_all("td")
        if len(cells) < 2:
            continue
        row_label = cells[0].get_text(strip=True).lower()
        row_data[row_label] = [cell.get_text(strip=True) for cell in cells[1:]]

    # Build quarterly results (take up to 6 most recent quarters)
    quarter_count = min(6, len(headers) - 1)
    for i in range(quarter_count):
        quarter_name = headers[i + 1] if i + 1 < len(headers) else f"Q{i + 1}"
        quarter: dict[str, Any] = {"quarter": quarter_name}

        for label, values in row_data.items():
            if i >= len(values):
                continue
            num = _parse_number(values[i].replace(",", ""))
            if num is None:
                continue

            if "sales" in label or "revenue" in label or "net sales" in label:
                quarter["revenue"] = num
            elif label in ("net profit", "profit", "pat"):
                quarter["profit"] = num
            elif "eps" in label:
                quarter["eps"] = num
            elif "opm" in label or "operating profit margin" in label:
                quarter["opm"] = num

        if len(quarter) > 1:  # Has at least one data point beyond the quarter name
            results.append(quarter)

    return results


def _parse_number(text: str) -> float | None:
    """Parse a numeric value from text, handling Cr/L suffixes."""
    if not text or text == "-" or text == "—":
        return None
    cleaned = re.sub(r"[^\d.\-]", "", text.replace(",", ""))
    if not cleaned:
        return None
    try:
        return float(cleaned)
    except ValueError:
        return None
