from typing import Any

from sqlalchemy import select

from app.config import Settings
from app.db.database import get_session_factory
from app.db.models import DocumentChunk, FinancialDocument
from app.pipeline.normalization import normalize_ticker
from app.rag.embeddings import embed_query


def _format_citation(doc: FinancialDocument, chunk: DocumentChunk) -> str:
    parts = [doc.title]
    if doc.fiscal_period:
        parts.append(doc.fiscal_period)
    parts.append(f"Page {chunk.page_number}")
    if chunk.section_title:
        parts.append(chunk.section_title)
    return " | ".join(parts)


async def retrieve_chunks(
    query: str,
    settings: Settings,
    symbol: str | None = None,
    doc_type: str | None = None,
    top_k: int | None = None,
) -> list[dict[str, Any]]:
    """Retrieve top-k semantically similar document chunks with page and section citations."""
    query_vector = await embed_query(query, settings=settings)
    limit = top_k or settings.rag_top_k
    distance_expr = DocumentChunk.embedding.cosine_distance(query_vector)

    stmt = (
        select(DocumentChunk, FinancialDocument, distance_expr.label("distance"))
        .join(FinancialDocument, DocumentChunk.document_id == FinancialDocument.id)
        .order_by(distance_expr)
        .limit(limit)
    )
    if symbol:
        resolved = normalize_ticker(symbol)
        stmt = stmt.where(DocumentChunk.symbol == resolved.display)
    if doc_type:
        stmt = stmt.where(FinancialDocument.doc_type == doc_type.strip().lower())

    session_factory = get_session_factory()
    async with session_factory() as session:
        rows = (await session.execute(stmt)).all()

    results: list[dict[str, Any]] = []
    for chunk, doc, distance in rows:
        similarity = round(max(0.0, 1.0 - float(distance)), 4)
        results.append(
            {
                "document_id": doc.id,
                "symbol": doc.symbol,
                "title": doc.title,
                "doc_type": doc.doc_type,
                "fiscal_period": doc.fiscal_period,
                "page_number": chunk.page_number,
                "section_title": chunk.section_title,
                "similarity": similarity,
                "citation": _format_citation(doc, chunk),
                "content": chunk.content,
            }
        )
    return results
