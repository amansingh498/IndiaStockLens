from typing import Any

from app.pipeline.normalization import normalize_ticker


async def get_annual_reports(symbol: str, query: str | None = None) -> dict[str, Any]:
    """Retrieve annual report and filing passages for a stock (RAG index populated in Phase 2)."""
    resolved = normalize_ticker(symbol)
    return {
        "symbol": resolved.display,
        "query": query,
        "status": "not_indexed",
        "passages": [],
        "message": (
            f"No annual report PDFs have been indexed for {resolved.display} yet. "
            "Use get_financial_metrics and get_corporate_announcements for live structured filings."
        ),
    }
