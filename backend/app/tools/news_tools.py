import asyncio
from typing import Any

import yfinance as yf

from app.config import get_settings
from app.pipeline.normalization import normalize_ticker
from app.sources.nse import fetch_nse
from app.sources.sebi import fetch_sebi


def _fetch_yf_news_sync(yahoo_symbol: str, limit: int) -> list[dict[str, Any]]:
    """Synchronously fetch and normalize recent news items from yfinance."""
    raw_items = yf.Ticker(yahoo_symbol).news or []
    normalized: list[dict[str, Any]] = []
    for item in raw_items[:limit]:
        if not isinstance(item, dict):
            continue
        content = item.get("content") if isinstance(item.get("content"), dict) else item
        provider = content.get("provider") if isinstance(content.get("provider"), dict) else {}
        canonical = content.get("canonicalUrl") if isinstance(content.get("canonicalUrl"), dict) else {}
        normalized.append(
            {
                "title": content.get("title") or item.get("title"),
                "publisher": provider.get("displayName") or item.get("publisher"),
                "link": canonical.get("url") or item.get("link"),
                "published_at": content.get("pubDate") or item.get("providerPublishTime"),
            }
        )
    return [entry for entry in normalized if entry.get("title")]


async def get_company_news(symbol: str, limit: int = 8) -> dict[str, Any]:
    """Fetch recent news headlines for a given Indian stock symbol."""
    resolved = normalize_ticker(symbol)
    bounded_limit = max(1, min(limit, 20))
    try:
        articles = await asyncio.to_thread(_fetch_yf_news_sync, resolved.yahoo_symbol, bounded_limit)
        return {
            "symbol": resolved.display,
            "status": "ok",
            "count": len(articles),
            "articles": articles,
        }
    except Exception as exc:
        return {"symbol": resolved.display, "status": "error", "error": str(exc), "articles": []}


async def get_corporate_announcements(symbol: str) -> dict[str, Any]:
    """Fetch NSE corporate actions, board meetings, insider trading, and SEBI regulatory items."""
    resolved = normalize_ticker(symbol)
    settings = get_settings()
    nse_res, sebi_res = await asyncio.gather(
        fetch_nse(resolved, settings),
        fetch_sebi(resolved, settings),
    )

    nse_data = nse_res.data if nse_res.status == "ok" and isinstance(nse_res.data, dict) else {}
    sebi_data = sebi_res.data if sebi_res.status == "ok" and isinstance(sebi_res.data, dict) else {}

    return {
        "symbol": resolved.display,
        "corporate_actions": nse_data.get("corporate_actions", []),
        "board_meetings": nse_data.get("board_meetings", []),
        "insider_trading": nse_data.get("insider_trading", []),
        "sebi_regulatory": sebi_data.get("latest", []),
        "sources": {
            "nse": nse_res.status,
            "sebi": sebi_res.status,
        },
    }
