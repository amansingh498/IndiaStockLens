import base64
from typing import Any

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.config import get_settings
from app.rag.ingestion import ingest_document
from app.rag.retrieval import retrieve_chunks

router = APIRouter(prefix="/documents", tags=["documents"])


class IngestDocumentRequest(BaseModel):
    symbol: str = Field(..., min_length=1, max_length=32)
    title: str = Field(..., min_length=2, max_length=256)
    doc_type: str = Field(default="annual_report", min_length=2, max_length=64)
    fiscal_period: str | None = Field(default=None, max_length=64)
    source_url: str | None = Field(default=None, max_length=512)
    text: str | None = None
    pdf_base64: str | None = None


class DocumentSearchRequest(BaseModel):
    query: str = Field(..., min_length=2, max_length=500)
    symbol: str | None = None
    doc_type: str | None = None
    top_k: int = Field(default=5, ge=1, le=20)


@router.post("/ingest")
async def ingest(payload: IngestDocumentRequest) -> dict[str, Any]:
    settings = get_settings()
    if not settings.gemini_api_key:
        raise HTTPException(status_code=503, detail="GEMINI_API_KEY is required for document ingestion.")
    if not payload.text and not payload.pdf_base64:
        raise HTTPException(status_code=400, detail="Provide either 'text' or 'pdf_base64'.")

    pdf_bytes = base64.b64decode(payload.pdf_base64) if payload.pdf_base64 else None
    pages = [(1, payload.text)] if payload.text and pdf_bytes is None else None

    return await ingest_document(
        symbol=payload.symbol,
        title=payload.title,
        doc_type=payload.doc_type,
        fiscal_period=payload.fiscal_period,
        source_url=payload.source_url,
        pdf_bytes=pdf_bytes,
        pages=pages,
        settings=settings,
    )


@router.post("/search")
async def search_documents(payload: DocumentSearchRequest) -> dict[str, Any]:
    settings = get_settings()
    if not settings.gemini_api_key:
        raise HTTPException(status_code=503, detail="GEMINI_API_KEY is required for document search.")

    hits = await retrieve_chunks(
        query=payload.query.strip(),
        settings=settings,
        symbol=payload.symbol,
        doc_type=payload.doc_type,
        top_k=payload.top_k,
    )
    return {"query": payload.query.strip(), "count": len(hits), "results": hits}
