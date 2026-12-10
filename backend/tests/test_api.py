from datetime import datetime, timezone
from unittest.mock import AsyncMock, patch

from fastapi.testclient import TestClient

from app.main import app
from app.models import AnalysisResponse, ScoreSet, SourceResult


client = TestClient(app)


def test_health_endpoint() -> None:
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_analyze_rejects_blank_ticker() -> None:
    response = client.get("/analyze/%20%20")
    assert response.status_code == 400


def test_analyze_returns_mocked_response() -> None:
    mock_response = AnalysisResponse(
        ticker="RELIANCE",
        company="Reliance Industries Limited",
        as_of=datetime.now(timezone.utc),
        price={"current": 2950.0, "currency": "INR"},
        news=[],
        filings=[],
        sentiment={},
        regulatory=[],
        scores=ScoreSet(
            data_confidence=8,
            investment_attractiveness=7,
            regulatory_risk=2,
            fundamentals=7,
            technicals=7,
            sentiment=6,
            institutional_trust=8,
            overall=75,
            label="Constructive",
        ),
        brief="Test brief for RELIANCE.",
        sources={"yahoo_finance": SourceResult(status="ok", data={"quote": {}})},
    )

    with patch("app.main.analyze_ticker", new=AsyncMock(return_value=mock_response)):
        response = client.get("/analyze/reliance")

    assert response.status_code == 200
    payload = response.json()
    assert payload["ticker"] == "RELIANCE"
    assert payload["scores"]["overall"] == 75
