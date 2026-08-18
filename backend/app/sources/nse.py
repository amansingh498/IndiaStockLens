import asyncio
import logging
from typing import Any

import httpx

from app.config import Settings
from app.models import SourceResult
from app.pipeline.normalization import ResolvedTicker

logger = logging.getLogger(__name__)

_NSE_BASE = "https://www.nseindia.com"
_NSE_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/120.0.0.0 Safari/537.36"
    ),
    "Accept": "application/json, text/plain, */*",
    "Accept-Language": "en-US,en;q=0.9",
    "Accept-Encoding": "gzip, deflate, br",
    "Referer": "https://www.nseindia.com/",
}


async def fetch_nse(ticker: ResolvedTicker, settings: Settings) -> SourceResult:
    """Fetch corporate actions, insider trading, and board meetings from NSE India."""
    timeout = settings.optional_source_timeout_seconds
    try:
        async with httpx.AsyncClient(
            timeout=timeout,
            headers=_NSE_HEADERS,
            follow_redirects=True,
        ) as client:
            # Step 1: Hit homepage to get session cookies (NSE requires this)
            home_resp = await client.get(
                _NSE_BASE,
                headers={"Accept": "text/html,application/xhtml+xml"},
            )
            # Extract cookies explicitly
            cookies = dict(home_resp.cookies)

            # Step 2: Fetch all three endpoints concurrently
            symbol = ticker.nse_symbol
            results = await asyncio.gather(
                _fetch_json(
                    client,
                    f"{_NSE_BASE}/api/corporate-actions?index=equities&symbol={symbol}",
                    cookies,
                ),
                _fetch_json(
                    client,
                    f"{_NSE_BASE}/api/corporateGovernance/insiderTrading?symbol={symbol}",
                    cookies,
                ),
                _fetch_json(
                    client,
                    f"{_NSE_BASE}/api/corporateGovernance/boardMeeting?symbol={symbol}",
                    cookies,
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
    cookies: dict[str, str] | None = None,
) -> Any:
    """Fetch a JSON endpoint, returning the parsed data."""
    response = await client.get(url, cookies=cookies)
    response.raise_for_status()
    return response.json()
