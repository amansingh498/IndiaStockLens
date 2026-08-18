import asyncio
import logging

import yfinance as yf

from app.config import Settings
from app.models import SourceResult
from app.pipeline.normalization import ResolvedTicker

logger = logging.getLogger(__name__)


async def fetch_yahoo_finance(
    ticker: ResolvedTicker,
    settings: Settings,
) -> SourceResult:
    """Fetch quote and stats directly from Yahoo Finance via yfinance."""
    try:
        data = await asyncio.to_thread(_fetch_yf_sync, ticker.yahoo_symbol)
        if not data:
            return SourceResult(status="error", error="yfinance returned no data.")
        return SourceResult(status="ok", data={"quote": data})
    except Exception as exc:
        logger.exception("yfinance fetch failed for %s", ticker.yahoo_symbol)
        return SourceResult(status="error", error=str(exc))


def _fetch_yf_sync(symbol: str) -> dict:
    """Synchronous yfinance call — run in a thread executor."""
    stock = yf.Ticker(symbol)
    info = stock.info or {}

    if not info or info.get("trailingPegRatio") is None and info.get("regularMarketPrice") is None:
        # .info may return a near-empty dict for invalid tickers
        fast = stock.fast_info
        if hasattr(fast, "last_price") and fast.last_price:
            info["regularMarketPrice"] = fast.last_price
            info["regularMarketDayHigh"] = getattr(fast, "day_high", None)
            info["regularMarketDayLow"] = getattr(fast, "day_low", None)
            info["regularMarketVolume"] = getattr(fast, "last_volume", None)
            info["regularMarketPreviousClose"] = getattr(fast, "previous_close", None)
            info["regularMarketOpen"] = getattr(fast, "open", None)
            info["marketCap"] = getattr(fast, "market_cap", None)

    # Restructure into the format the analyzer expects: {quote: {...}, stats: {...}}
    quote_keys = {
        "regularMarketPrice", "regularMarketChange", "regularMarketChangePercent",
        "regularMarketOpen", "regularMarketDayHigh", "regularMarketDayLow",
        "regularMarketVolume", "regularMarketPreviousClose",
        "currency", "financialCurrency", "exchange",
        "longName", "shortName", "name",
        "marketCap", "currentPrice",
    }
    stats_keys = {
        "trailingPE", "forwardPE", "trailingEps",
        "beta", "bookValue", "priceToBook",
        "fiftyTwoWeekHigh", "fiftyTwoWeekLow",
        "heldPercentInstitutions", "heldPercentInsiders",
        "targetMeanPrice", "recommendationKey",
    }

    quote_data = {}
    stats_data = {}
    for key, value in info.items():
        if value is None:
            continue
        if key in quote_keys:
            quote_data[key] = value
        elif key in stats_keys:
            stats_data[key] = value

    # Map yfinance field names to what the analyzer already looks for
    if "heldPercentInstitutions" in stats_data:
        stats_data["held_pct_institutions"] = stats_data.pop("heldPercentInstitutions")
    if "heldPercentInsiders" in stats_data:
        stats_data["held_pct_insiders"] = stats_data.pop("heldPercentInsiders")
    if "recommendationKey" in stats_data:
        stats_data["recommendation"] = stats_data.pop("recommendationKey")
    if "targetMeanPrice" in stats_data:
        stats_data["analyst_target"] = stats_data.pop("targetMeanPrice")

    return {"quote": quote_data, "stats": stats_data}
