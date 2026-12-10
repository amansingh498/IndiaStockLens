from io import BytesIO
import re
from typing import Any

from pypdf import PdfReader

from app.config import Settings
from app.db.database import get_session_factory, init_db
from app.db.models import DocumentChunk, FinancialDocument
from app.pipeline.normalization import normalize_ticker
from app.rag.embeddings import embed_texts

_HEADING_RE = re.compile(r"^[A-Z][A-Za-z0-9\s,&\-:/()]{3,80}$")


def extract_pdf_pages(pdf_bytes: bytes) -> list[tuple[int, str]]:
    """Extract 1-indexed (page_number, text) pairs from a PDF byte payload."""
    reader = PdfReader(BytesIO(pdf_bytes))
    pages: list[tuple[int, str]] = []
    for idx, page in enumerate(reader.pages, start=1):
        text = (page.extract_text() or "").strip()
        if text:
            pages.append((idx, text))
    return pages


def _detect_section_title(text: str) -> str | None:
    """Return the first short heading-like line in a page/chunk, if present."""
    for raw_line in text.splitlines()[:5]:
        line = " ".join(raw_line.split())
        if _HEADING_RE.match(line) and not line.endswith("."):
            return line
    return None


def chunk_pages(
    pages: list[tuple[int, str]],
    chunk_size: int = 1000,
    chunk_overlap: int = 150,
) -> list[dict[str, Any]]:
    """Split extracted pages into overlapping chunks while preserving page & section metadata."""
    if chunk_size <= 0:
        raise ValueError("chunk_size must be positive.")
    step = max(1, chunk_size - max(0, chunk_overlap))

    chunks: list[dict[str, Any]] = []
    chunk_index = 0
    for page_number, raw_text in pages:
        cleaned = " ".join(raw_text.split())
        if not cleaned:
            continue
        section_title = _detect_section_title(raw_text)
        start = 0
        while start < len(cleaned):
            end = start + chunk_size
            content = cleaned[start:end].strip()
            if content:
                chunks.append(
                    {
                        "chunk_index": chunk_index,
                        "page_number": page_number,
                        "section_title": section_title,
                        "content": content,
                    }
                )
                chunk_index += 1
            if end >= len(cleaned):
                break
            start += step
    return chunks


async def ingest_document(
    *,
    symbol: str,
    title: str,
    doc_type: str,
    settings: Settings,
    pdf_bytes: bytes | None = None,
    pages: list[tuple[int, str]] | None = None,
    fiscal_period: str | None = None,
    source_url: str | None = None,
) -> dict[str, Any]:
    """Extract, chunk, embed, and persist a financial document in pgvector."""
    resolved = normalize_ticker(symbol)
    extracted_pages = extract_pdf_pages(pdf_bytes) if pdf_bytes is not None else (pages or [])
    if not extracted_pages:
        raise ValueError("Document contains no extractable text.")

    chunks = chunk_pages(
        extracted_pages,
        chunk_size=settings.rag_chunk_size,
        chunk_overlap=settings.rag_chunk_overlap,
    )
    vectors = await embed_texts([c["content"] for c in chunks], settings=settings)

    await init_db()
    session_factory = get_session_factory()
    async with session_factory() as session:
        doc = FinancialDocument(
            symbol=resolved.display,
            title=title.strip(),
            doc_type=doc_type.strip().lower(),
            fiscal_period=fiscal_period,
            source_url=source_url,
        )
        session.add(doc)
        await session.flush()

        for chunk, vec in zip(chunks, vectors, strict=True):
            session.add(
                DocumentChunk(
                    document_id=doc.id,
                    symbol=resolved.display,
                    chunk_index=chunk["chunk_index"],
                    page_number=chunk["page_number"],
                    section_title=chunk["section_title"],
                    content=chunk["content"],
                    embedding=vec,
                )
            )
        await session.commit()

        return {
            "document_id": doc.id,
            "symbol": resolved.display,
            "title": doc.title,
            "doc_type": doc.doc_type,
            "fiscal_period": doc.fiscal_period,
            "chunks_indexed": len(chunks),
        }
