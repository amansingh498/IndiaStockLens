from unittest.mock import AsyncMock, patch

from app.models import SourceResult
from app.tools import (
    RESEARCH_TOOLS,
    calculate_returns,
    compare_companies,
    get_annual_reports,
    get_company_news,
    get_corporate_announcements,
    get_financial_metrics,
    get_stock_price,
)


def test_research_tools_registry_complete() -> None:
    names = {fn.__name__ for fn in RESEARCH_TOOLS}
    assert names == {
        "get_stock_price",
        "get_financial_metrics",
        "calculate_returns",
        "compare_companies",
        "get_company_news",
        "get_corporate_announcements",
        "get_annual_reports",
    }


async def test_get_stock_price_unwraps_yahoo_payload() -> None:
    mock_result = SourceResult(
        status="ok",
        data={
            "quote": {
                "quote": {
                    "regularMarketPrice": 2950.5,
                    "regularMarketPreviousClose": 2920.0,
                    "regularMarketChange": 30.5,
                    "regularMarketChangePercent": 1.04,
                    "currency": "INR",
                    "longName": "Reliance Industries Limited",
                },
                "stats": {},
            }
        },
    )
    with patch("app.tools.stock_tools.fetch_yahoo_finance", new=AsyncMock(return_value=mock_result)):
        res = await get_stock_price("reliance.ns")

    assert res["status"] == "ok"
    assert res["symbol"] == "RELIANCE"
    assert res["price"] == 2950.5
    assert res["name"] == "Reliance Industries Limited"


async def test_get_financial_metrics_combines_yahoo_and_screener() -> None:
    yahoo_res = SourceResult(
        status="ok",
        data={"quote": {"quote": {"marketCap": 1900000000000}, "stats": {"trailingPE": 28.4}}},
    )
    screener_res = SourceResult(
        status="ok",
        data={"overview": {"roe": "15.2%"}, "quarterly": {"sales": [100, 110]}},
    )
    with (
        patch("app.tools.stock_tools.fetch_yahoo_finance", new=AsyncMock(return_value=yahoo_res)),
        patch("app.tools.stock_tools.fetch_screener", new=AsyncMock(return_value=screener_res)),
    ):
        res = await get_financial_metrics("TCS")

    assert res["symbol"] == "TCS"
    assert res["valuation_and_stats"]["trailingPE"] == 28.4
    assert res["screener_overview"]["roe"] == "15.2%"
    assert res["sources"] == {"yahoo_finance": "ok", "screener": "ok"}


async def test_calculate_returns_metrics_and_validation() -> None:
    bad = await calculate_returns("TCS", period="10y")
    assert bad["status"] == "error"

    with patch("app.tools.stock_tools._fetch_history_closes", return_value=[100.0, 110.0, 99.0, 120.0]):
        res = await calculate_returns("TCS", period="1mo")

    assert res["status"] == "ok"
    assert res["start_price"] == 100.0
    assert res["end_price"] == 120.0
    assert res["total_return_pct"] == 20.0
    assert res["max_drawdown_pct"] == -10.0
    assert res["trading_days"] == 4


async def test_compare_companies_requires_two_symbols() -> None:
    res = await compare_companies(["TCS", "tcs.ns"])
    assert res["status"] == "error"

    with (
        patch("app.tools.stock_tools.get_stock_price", new=AsyncMock(side_effect=[{"price": 4000}, {"price": 1800}])),
        patch("app.tools.stock_tools.get_financial_metrics", new=AsyncMock(side_effect=[{"pe": 30}, {"pe": 25}])),
    ):
        comp = await compare_companies(["TCS", "INFY"])

    assert comp["status"] == "ok"
    assert comp["symbols"] == ["TCS", "INFY"]
    assert len(comp["companies"]) == 2


async def test_get_company_news_and_announcements() -> None:
    fake_articles = [{"title": "TCS wins deal", "publisher": "ET", "link": "https://example.com", "published_at": "2026-12-01"}]
    with patch("app.tools.news_tools._fetch_yf_news_sync", return_value=fake_articles):
        news = await get_company_news("TCS")

    assert news["status"] == "ok"
    assert news["count"] == 1
    assert news["articles"][0]["title"] == "TCS wins deal"

    nse_res = SourceResult(status="ok", data={"corporate_actions": [{"subject": "Dividend"}], "board_meetings": [], "insider_trading": []})
    sebi_res = SourceResult(status="ok", data={"latest": []})
    with (
        patch("app.tools.news_tools.fetch_nse", new=AsyncMock(return_value=nse_res)),
        patch("app.tools.news_tools.fetch_sebi", new=AsyncMock(return_value=sebi_res)),
    ):
        ann = await get_corporate_announcements("TCS")

    assert ann["symbol"] == "TCS"
    assert ann["corporate_actions"] == [{"subject": "Dividend"}]


async def test_get_annual_reports_returns_not_indexed_stub() -> None:
    from app.config import Settings

    with (
        patch("app.tools.analysis_tools.get_settings", return_value=Settings(gemini_api_key="test-key")),
        patch("app.tools.analysis_tools.retrieve_chunks", new=AsyncMock(return_value=[])),
    ):
        res = await get_annual_reports("ONGC", query="capex")
    assert res["symbol"] == "ONGC"
    assert res["status"] == "not_indexed"


async def test_get_annual_reports_returns_passages_when_indexed() -> None:
    from app.config import Settings

    fake_hits = [{"citation": "ONGC AR FY25 | Page 10", "content": "Capex guidance is INR 30,000 Cr."}]
    with (
        patch("app.tools.analysis_tools.get_settings", return_value=Settings(gemini_api_key="test-key")),
        patch("app.tools.analysis_tools.retrieve_chunks", new=AsyncMock(return_value=fake_hits)),
    ):
        res = await get_annual_reports("ONGC", query="capex")
    assert res["status"] == "ok"
    assert res["count"] == 1
    assert res["passages"][0]["citation"] == "ONGC AR FY25 | Page 10"
