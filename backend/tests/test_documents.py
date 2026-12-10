from unittest.mock import AsyncMock, patch

from fastapi.testclient import TestClient

from app.config import Settings
from app.main import app


client = TestClient(app)


def test_documents_ingest_requires_gemini_key() -> None:
    with patch("app.api.documents.get_settings", return_value=Settings(gemini_api_key=None)):
        response = client.post(
            "/documents/ingest",
            json={"symbol": "TCS", "title": "TCS AR", "text": "Sample text"},
        )
    assert response.status_code == 503


def test_documents_ingest_requires_text_or_pdf() -> None:
    with patch("app.api.documents.get_settings", return_value=Settings(gemini_api_key="test-key")):
        response = client.post(
            "/documents/ingest",
            json={"symbol": "TCS", "title": "TCS AR"},
        )
    assert response.status_code == 400


def test_documents_ingest_and_search_success() -> None:
    ingest_payload = {
        "document_id": 1,
        "symbol": "TCS",
        "title": "TCS Annual Report FY25",
        "doc_type": "annual_report",
        "fiscal_period": "FY25",
        "chunks_indexed": 3,
    }
    search_hits = [
        {
            "document_id": 1,
            "symbol": "TCS",
            "title": "TCS Annual Report FY25",
            "page_number": 5,
            "citation": "TCS Annual Report FY25 | FY25 | Page 5",
            "similarity": 0.91,
            "content": "AI and Cloud revenue expanded.",
        }
    ]

    with (
        patch("app.api.documents.get_settings", return_value=Settings(gemini_api_key="test-key")),
        patch("app.api.documents.ingest_document", new=AsyncMock(return_value=ingest_payload)),
        patch("app.api.documents.retrieve_chunks", new=AsyncMock(return_value=search_hits)),
    ):
        ingest_resp = client.post(
            "/documents/ingest",
            json={"symbol": "TCS", "title": "TCS Annual Report FY25", "text": "AI and Cloud revenue expanded."},
        )
        search_resp = client.post(
            "/documents/search",
            json={"query": "AI and Cloud revenue", "symbol": "TCS"},
        )

    assert ingest_resp.status_code == 200
    assert ingest_resp.json()["chunks_indexed"] == 3
    assert search_resp.status_code == 200
    assert search_resp.json()["count"] == 1
    assert search_resp.json()["results"][0]["citation"] == "TCS Annual Report FY25 | FY25 | Page 5"
