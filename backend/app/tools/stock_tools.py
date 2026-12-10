import asyncio
import math
from typing import Any

import yfinance as yf

from app.config import get_settings
from app.pipeline.normalization import normalize_ticker
from app.sources.screener import fetch_screener
from app.sources.yahoo import fetch_yahoo_finance

SUPPORTED_PERIODS = {"5d", "1mo", "3mo", "6mo", "1y", "2y", "5y"}


def _extract_yahoo_payload(source_data: dict[str, Any] | list[Any] | None) -> tuple[dict[str, Any], dict[str, Any]]:
    """Unwrap Yahoo Finance source payload into (quote, stats) dictionaries."""
    if not isinstance(source_data, dict):
        return {}, {}
    nested = source_data.get("quote")
    if not isinstance(nested, dict):
        return {}, {}
    quote = nested.get("quote") if isinstance(nested.get("quote"), dict) else {}
    stats = nested.get("stats") if isinstance(nested.get("stats"), dict) else {}
    return quote, stats


async def get_stock_price(symbol: str) -> dict[str, Any]:
    """Fetch live quote and intraday range for an NSE-listed Indian stock."""
    resolved = normalize_ticker(symbol)
    settings = get_settings()
    result = await fetch_yahoo_finance(resolved, settings)
    if result.status != "ok":
        return {"symbol": resolved.display, "status": result.status, "error": result.error}

    quote, _ = _extract_yahoo_payload(result.data)
    return {
        "symbol": resolved.display,
        "yahoo_symbol": resolved.yahoo_symbol,
        "status": "ok",
        "price": quote.get("regularMarketPrice") or quote.get("currentPrice"),
        "previous_close": quote.get("regularMarketPreviousClose"),
        "change": quote.get("regularMarketChange"),
        "change_percent": quote.get("regularMarketChangePercent"),
        "day_high": quote.get("regularMarketDayHigh"),
        "day_low": quote.get("regularMarketDayLow"),
        "volume": quote.get("regularMarketVolume"),
        "market_cap": quote.get("marketCap"),
        "currency": quote.get("currency", "INR"),
        "name": quote.get("longName") or quote.get("shortName"),
    }


async def get_financial_metrics(symbol: str) -> dict[str, Any]:
    """Fetch valuation ratios, overview metrics, and quarterly financials for a stock."""
    resolved = normalize_ticker(symbol)
    settings = get_settings()
    yahoo_res, screener_res = await asyncio.gather(
        fetch_yahoo_finance(resolved, settings),
        fetch_screener(resolved, settings),
    )

    quote, stats = _extract_yahoo_payload(yahoo_res.data if yahoo_res.status == "ok" else None)
    screener_data = screener_res.data if screener_res.status == "ok" and isinstance(screener_res.data, dict) else {}

    return {
        "symbol": resolved.display,
        "name": quote.get("longName") or quote.get("shortName"),
        "market_cap": quote.get("marketCap"),
        "valuation_and_stats": stats,
        "screener_overview": screener_data.get("overview", {}),
        "quarterly_financials": screener_data.get("quarterly", {}),
        "sources": {
            "yahoo_finance": yahoo_res.status,
            "screener": screener_res.status,
        },
    }


def _compute_return_metrics(closes: list[float]) -> dict[str, Any]:
    """Compute total return, annualized volatility, and max drawdown from closing prices."""
    start_price = closes[0]
    end_price = closes[-1]
    total_return_pct = ((end_price - start_price) / start_price) * 100.0 if start_price else 0.0

    daily_returns = [
        (closes[i] - closes[i - 1]) / closes[i - 1]
        for i in range(1, len(closes))
        if closes[i - 1] > 0
    ]
    if len(daily_returns) >= 2:
        mean_ret = sum(daily_returns) / len(daily_returns)
        variance = sum((r - mean_ret) ** 2 for r in daily_returns) / (len(daily_returns) - 1)
        annualized_vol_pct = math.sqrt(variance) * math.sqrt(252) * 100.0
    else:
        annualized_vol_pct = 0.0

    peak = closes[0]
    max_drawdown_pct = 0.0
    for price in closes:
        if price > peak:
            peak = price
        if peak > 0:
            drawdown = ((price - peak) / peak) * 100.0
            if drawdown < max_drawdown_pct:
                max_drawdown_pct = drawdown

    return {
        "start_price": round(start_price, 2),
        "end_price": round(end_price, 2),
        "total_return_pct": round(total_return_pct, 2),
        "annualized_volatility_pct": round(annualized_vol_pct, 2),
        "max_drawdown_pct": round(max_drawdown_pct, 2),
        "trading_days": len(closes),
    }


def _fetch_history_closes(yahoo_symbol: str, period: str) -> list[float]:
    """Synchronously fetch closing prices from yfinance for a given period."""
    hist = yf.Ticker(yahoo_symbol).history(period=period)
    if hist is None or hist.empty or "Close" not in hist:
        return []
    return [float(val) for val in hist["Close"].dropna().tolist()]


async def calculate_returns(symbol: str, period: str = "1mo") -> dict[str, Any]:
    """Calculate historical return, volatility, and max drawdown over a supported period."""
    resolved = normalize_ticker(symbol)
    normalized_period = period.strip().lower()
    if normalized_period not in SUPPORTED_PERIODS:
        return {
            "symbol": resolved.display,
            "status": "error",
            "error": f"Unsupported period '{period}'. Use one of: {sorted(SUPPORTED_PERIODS)}.",
        }

    closes = await asyncio.to_thread(_fetch_history_closes, resolved.yahoo_symbol, normalized_period)
    if len(closes) < 2:
        return {
            "symbol": resolved.display,
            "period": normalized_period,
            "status": "error",
            "error": "Insufficient historical price data.",
        }

    metrics = _compute_return_metrics(closes)
    return {
        "symbol": resolved.display,
        "period": normalized_period,
        "status": "ok",
        **metrics,
    }


async def compare_companies(symbols: list[str]) -> dict[str, Any]:
    """Compare price and financial metrics across multiple NSE-listed companies (max 5)."""
    cleaned = [normalize_ticker(s).display for s in symbols if s and s.strip()]
    unique_symbols = list(dict.fromkeys(cleaned))[:5]
    if len(unique_symbols) < 2:
        return {"status": "error", "error": "Provide at least 2 valid ticker symbols to compare."}

    prices, metrics = await asyncio.gather(
        asyncio.gather(*(get_stock_price(sym) for sym in unique_symbols)),
        asyncio.gather(*(get_financial_metrics(sym) for sym in unique_symbols)),
    )

    companies = [
        {"symbol": sym, "price": price_data, "metrics": metric_data}
        for sym, price_data, metric_data in zip(unique_symbols, prices, metrics, strict=True)
    ]
    return {"status": "ok", "symbols": unique_symbols, "companies": companies}
