from unittest.mock import AsyncMock, MagicMock, patch

from app.config import Settings
from app.pipeline.normalization import normalize_ticker
from app.sources.nse import fetch_nse


async def test_fetch_nse_queries_updated_endpoints() -> None:
    requested_urls: list[str] = []

    async def fake_get(url: str, **kwargs):
        requested_urls.append(url)
        resp = MagicMock()
        resp.raise_for_status.return_value = None
        if "corporates-corporateActions" in url:
            resp.json.return_value = [{"comp": "Tata Consultancy Services Limited"}]
        elif "corporates-pit" in url:
            resp.json.return_value = {"data": [{"acqName": "Tata Sons"}]}
        elif "corporate-board-meetings" in url:
            resp.json.return_value = [{"bm_purpose": "Board Meeting Intimation"}]
        else:
            resp.json.return_value = {}
        return resp

    fake_client = MagicMock()
    fake_client.get = AsyncMock(side_effect=fake_get)
    fake_client.__aenter__ = AsyncMock(return_value=fake_client)
    fake_client.__aexit__ = AsyncMock(return_value=False)

    with patch("app.sources.nse.httpx.AsyncClient", return_value=fake_client):
        result = await fetch_nse(normalize_ticker("TCS"), Settings())

    assert result.status == "ok"
    assert isinstance(result.data, dict)
    assert "corporate_actions" in result.data
    assert "insider_trading" in result.data
    assert "board_meetings" in result.data
    assert any("corporates-corporateActions" in u for u in requested_urls)
    assert any("corporates-pit" in u for u in requested_urls)
    assert any("corporate-board-meetings" in u for u in requested_urls)
