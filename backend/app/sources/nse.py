import asyncio
import logging
from typing import Any
from urllib.parse import quote

import httpx

from app.config import Settings
from app.models import SourceResult
from app.pipeline.normalization import ResolvedTicker

logger = logging.getLogger(__name__)

_NSE_BASE = "https://www.nseindia.in"
_NSE_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/131.0.0.0 Safari/537.36"
    ),
    "Accept": "application/json, text/plain, */*",
    "Accept-Language": "en-US,en;q=0.9",
    "Referer": f"{_NSE_BASE}/",
}


async def fetch_nse(ticker: ResolvedTicker, settings: Settings) -> SourceResult:
    """Fetch corporate actions, insider trading, and board meetings from NSE India."""
    timeout = settings.optional_source_timeout_seconds
    symbol = quote(ticker.nse_symbol, safe="")
    quote_page_url = f"{_NSE_BASE}/get-quotes/equity?symbol={symbol}"
    try:
        async with httpx.AsyncClient(
            timeout=timeout,
            headers=_NSE_HEADERS,
            follow_redirects=True,
        ) as client:
            # Step 1: Prime session cookies on NSE quote page (uses client's cookie jar)
            await client.get(
                quote_page_url,
                headers={"Accept": "text/html,application/xhtml+xml"},
            )

            # Step 2: Fetch all three endpoints concurrently with the quote page as Referer
            api_headers = {"Referer": quote_page_url}
            results = await asyncio.gather(
                _fetch_json(
                    client,
                    f"{_NSE_BASE}/api/corporates-corporateActions?index=equities&symbol={symbol}",
                    api_headers,
                ),
                _fetch_json(
                    client,
                    f"{_NSE_BASE}/api/corporates-pit?index=equities&symbol={symbol}",
                    api_headers,
                ),
                _fetch_json(
                    client,
                    f"{_NSE_BASE}/api/corporate-board-meetings?index=equities&symbol={symbol}",
                    api_headers,
                ),
                return_exceptions=True,
            )

            data: dict[str, Any] = {}
            errors: list[str] = []

            for key, result in zip(
                ("corporate_actions", "insider_trading", "board_meetings"),
                results,
                strict=True,
            ):
                if isinstance(result, Exception):
                    errors.append(f"{key}: {result}")
                    logger.warning("NSE %s failed: %s", key, result)
                else:
                    data[key] = result

            if not data and errors:
                return SourceResult(status="error", error="; ".join(errors))
            if errors:
                data["_errors"] = errors

            return SourceResult(status="ok", data=data)

    except Exception as exc:
        logger.exception("NSE fetch failed for %s", ticker.nse_symbol)
        return SourceResult(status="error", error=str(exc))


async def _fetch_json(
    client: httpx.AsyncClient,
    url: str,
    headers: dict[str, str] | None = None,
) -> Any:
    """Fetch a JSON endpoint, returning the parsed data."""
    response = await client.get(url, headers=headers)
    response.raise_for_status()
    return response.json()
