from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from fastapi.testclient import TestClient

from app.config import Settings
from app.main import app
from app.services.research_agent import _execute_tool_call, run_research_query


client = TestClient(app)


def test_research_endpoint_requires_gemini_key() -> None:
    with patch("app.api.research.get_settings", return_value=Settings(gemini_api_key=None)):
        response = client.post("/research", json={"query": "Analyze TCS"})
    assert response.status_code == 503


def test_research_endpoint_rejects_short_query() -> None:
    response = client.post("/research", json={"query": "hi"})
    assert response.status_code == 422


def test_research_endpoint_graph_mode_returns_intent_and_citations() -> None:
    fake_state = {
        "intent": "comparison",
        "verification_passed": True,
        "final_answer": "TCS has higher ROE than INFY.",
        "citations": ["Tool: compare_companies({'symbols': ['TCS', 'INFY']})"],
        "tool_results": [
            {"name": "compare_companies", "arguments": {"symbols": ["TCS", "INFY"]}, "status": "ok", "result": {}}
        ],
    }
    with (
        patch("app.api.research.get_settings", return_value=Settings(gemini_api_key="test-key")),
        patch("app.api.research.run_research_graph", new=AsyncMock(return_value=fake_state)),
    ):
        response = client.post("/research", json={"query": "Compare TCS and INFY"})

    assert response.status_code == 200
    data = response.json()
    assert data["intent"] == "comparison"
    assert data["verification_passed"] is True
    assert len(data["citations"]) == 1
    assert data["tool_calls"][0]["name"] == "compare_companies"


async def test_execute_unknown_tool_returns_error_record() -> None:
    record = await _execute_tool_call("non_existent_tool", {"symbol": "TCS"})
    assert record.status == "error"
    assert "Unknown tool" in record.result["error"]


async def test_run_research_query_executes_tool_calls_and_synthesizes() -> None:
    first_turn = SimpleNamespace(
        candidates=[SimpleNamespace(content={"role": "model", "parts": []})],
        function_calls=[SimpleNamespace(name="get_stock_price", args={"symbol": "TCS"})],
        text="",
    )
    second_turn = SimpleNamespace(
        candidates=[SimpleNamespace(content={"role": "model", "parts": []})],
        function_calls=[],
        text="TCS is currently trading at INR 4000.",
    )

    fake_client = SimpleNamespace(
        aio=SimpleNamespace(
            models=SimpleNamespace(
                generate_content=AsyncMock(side_effect=[first_turn, second_turn])
            )
        )
    )

    with (
        patch("app.services.research_agent._create_genai_client", return_value=fake_client),
        patch.dict(
            "app.services.research_agent._TOOL_REGISTRY",
            {"get_stock_price": AsyncMock(return_value={"symbol": "TCS", "price": 4000.0})},
        ),
    ):
        result = await run_research_query(
            query="What is the price of TCS?",
            settings=Settings(gemini_api_key="test-key"),
        )

    assert result.answer == "TCS is currently trading at INR 4000."
    assert len(result.tool_calls) == 1
    assert result.tool_calls[0].name == "get_stock_price"
    assert result.tool_calls[0].status == "ok"
    assert result.tool_calls[0].result["price"] == 4000.0
