from typing import Any

from app.config import get_settings
from app.pipeline.normalization import normalize_ticker
from app.rag.retrieval import retrieve_chunks


async def get_annual_reports(symbol: str, query: str | None = None) -> dict[str, Any]:
    """Retrieve relevant passages with page/section citations from ingested financial documents."""
    resolved = normalize_ticker(symbol)
    settings = get_settings()
    if not settings.gemini_api_key:
        return {
            "symbol": resolved.display,
            "query": query,
            "status": "not_configured",
            "passages": [],
            "message": "GEMINI_API_KEY is required for RAG embedding search.",
        }

    search_query = (query or f"{resolved.display} financial performance outlook risks").strip()
    try:
        passages = await retrieve_chunks(
            query=search_query,
            settings=settings,
            symbol=resolved.display,
        )
    except Exception as exc:
        return {
            "symbol": resolved.display,
            "query": search_query,
            "status": "error",
            "passages": [],
            "error": str(exc),
        }

    if not passages:
        return {
            "symbol": resolved.display,
            "query": search_query,
            "status": "not_indexed",
            "passages": [],
            "message": (
                f"No annual report or filing passages indexed for {resolved.display} yet. "
                "Ingest a document via POST /documents/ingest or use live structured tools."
            ),
        }

    return {
        "symbol": resolved.display,
        "query": search_query,
        "status": "ok",
        "count": len(passages),
        "passages": passages,
    }
