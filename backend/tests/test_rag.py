from contextlib import asynccontextmanager
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

from app.config import Settings
from app.db.models import DocumentChunk, FinancialDocument
from app.rag.embeddings import embed_texts
from app.rag.ingestion import chunk_pages, ingest_document
from app.rag.retrieval import retrieve_chunks


def test_chunk_pages_preserves_page_and_section_metadata() -> None:
    pages = [
        (1, "Management Discussion and Analysis\nRevenue grew 14% YoY across digital services."),
        (2, "Risk Factors\n" + ("Currency volatility may affect margins. " * 40)),
    ]
    chunks = chunk_pages(pages, chunk_size=200, chunk_overlap=40)

    assert len(chunks) >= 3
    assert chunks[0]["page_number"] == 1
    assert chunks[0]["section_title"] == "Management Discussion and Analysis"
    assert chunks[1]["page_number"] == 2
    assert chunks[1]["section_title"] == "Risk Factors"
    assert [c["chunk_index"] for c in chunks] == list(range(len(chunks)))


async def test_embed_texts_batches_and_returns_vectors() -> None:
    fake_embeddings = [SimpleNamespace(values=[0.1, 0.2]), SimpleNamespace(values=[0.3, 0.4])]
    fake_client = SimpleNamespace(
        aio=SimpleNamespace(
            models=SimpleNamespace(
                embed_content=AsyncMock(return_value=SimpleNamespace(embeddings=fake_embeddings))
            )
        )
    )
    with patch("app.rag.embeddings._create_genai_client", return_value=fake_client):
        vectors = await embed_texts(["chunk 1", "chunk 2"], settings=Settings(gemini_api_key="test-key"))

    assert vectors == [[0.1, 0.2], [0.3, 0.4]]


async def test_ingest_document_persists_chunks_with_mocked_db() -> None:
    added_objects: list[object] = []

    class FakeSession:
        def add(self, obj: object) -> None:
            added_objects.append(obj)

        async def flush(self) -> None:
            for obj in added_objects:
                if isinstance(obj, FinancialDocument) and obj.id is None:
                    obj.id = 42

        async def commit(self) -> None:
            return None

    @asynccontextmanager
    async def fake_session_factory():
        yield FakeSession()

    with (
        patch("app.rag.ingestion.init_db", new=AsyncMock()),
        patch("app.rag.ingestion.get_session_factory", return_value=fake_session_factory),
        patch("app.rag.ingestion.embed_texts", new=AsyncMock(return_value=[[0.5] * 768])),
    ):
        result = await ingest_document(
            symbol="tcs.ns",
            title="TCS Annual Report FY25",
            doc_type="annual_report",
            fiscal_period="FY25",
            pages=[(12, "Capital Allocation\nCompany announced a dividend.")],
            settings=Settings(gemini_api_key="test-key"),
        )

    assert result["document_id"] == 42
    assert result["symbol"] == "TCS"
    assert result["chunks_indexed"] == 1
    chunks = [obj for obj in added_objects if isinstance(obj, DocumentChunk)]
    assert len(chunks) == 1
    assert chunks[0].page_number == 12
    assert chunks[0].section_title == "Capital Allocation"


async def test_retrieve_chunks_formats_citations() -> None:
    doc = FinancialDocument(
        id=7,
        symbol="RELIANCE",
        title="Reliance Annual Report",
        doc_type="annual_report",
        fiscal_period="FY25",
    )
    chunk = DocumentChunk(
        id=99,
        document_id=7,
        symbol="RELIANCE",
        chunk_index=0,
        page_number=45,
        section_title="Jio Platforms",
        content="Jio ARPU rose to INR 203.",
        embedding=[0.1] * 768,
    )

    fake_result = MagicMock()
    fake_result.all.return_value = [(chunk, doc, 0.12)]

    class FakeSession:
        async def execute(self, stmt):
            return fake_result

    @asynccontextmanager
    async def fake_session_factory():
        yield FakeSession()

    with (
        patch("app.rag.retrieval.embed_query", new=AsyncMock(return_value=[0.1] * 768)),
        patch("app.rag.retrieval.get_session_factory", return_value=fake_session_factory),
    ):
        hits = await retrieve_chunks(
            query="What is Jio ARPU?",
            symbol="RELIANCE",
            settings=Settings(gemini_api_key="test-key"),
        )

    assert len(hits) == 1
    assert hits[0]["citation"] == "Reliance Annual Report | FY25 | Page 45 | Jio Platforms"
    assert hits[0]["similarity"] == 0.88
    assert "203" in hits[0]["content"]
