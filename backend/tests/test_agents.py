from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from app.agents.graph import run_research_graph
from app.agents.nodes import _heuristic_classify, plan_research
from app.config import Settings


def test_heuristic_classify_and_plan_routes() -> None:
    intent, symbols = _heuristic_classify("Why did ONGC fall 4% today?")
    assert intent == "event_analysis"
    assert symbols == ["ONGC"]

    plan = plan_research({"query": "Why did ONGC fall 4% today?", "intent": intent, "symbols": symbols})["plan"]
    tool_names = [step["tool"] for step in plan]
    assert tool_names == [
        "get_stock_price",
        "calculate_returns",
        "get_company_news",
        "get_corporate_announcements",
    ]

    comp_intent, comp_symbols = _heuristic_classify("Compare TCS and INFY")
    assert comp_intent == "comparison"
    assert comp_symbols == ["TCS", "INFY"]
    comp_plan = plan_research({"query": "Compare TCS and INFY", "intent": comp_intent, "symbols": comp_symbols})["plan"]
    assert comp_plan[0]["tool"] == "compare_companies"


async def test_run_research_graph_retries_on_failed_verification_and_finalizes() -> None:
    responses = [
        SimpleNamespace(text='{"intent": "event_analysis", "symbols": ["ONGC"]}'),
        SimpleNamespace(text="Initial draft missing facts."),
        SimpleNamespace(text='{"passed": false, "notes": "Add price drop percentage."}'),
        SimpleNamespace(text="**Verified Facts**: ONGC fell 4.0% [Tool: get_stock_price]."),
        SimpleNamespace(text='{"passed": true, "notes": ""}'),
    ]
    fake_client = SimpleNamespace(
        aio=SimpleNamespace(
            models=SimpleNamespace(generate_content=AsyncMock(side_effect=responses))
        )
    )

    mock_tools = {
        "get_stock_price": AsyncMock(return_value={"symbol": "ONGC", "change_percent": -4.0}),
        "calculate_returns": AsyncMock(return_value={"symbol": "ONGC", "total_return_pct": -4.0}),
        "get_company_news": AsyncMock(return_value={"symbol": "ONGC", "articles": []}),
        "get_corporate_announcements": AsyncMock(return_value={"symbol": "ONGC", "corporate_actions": []}),
    }

    with (
        patch("app.agents.nodes._create_genai_client", return_value=fake_client),
        patch.dict("app.agents.nodes._TOOL_MAP", mock_tools),
    ):
        state = await run_research_graph(
            query="Why did ONGC fall 4% today?",
            settings=Settings(gemini_api_key="test-key"),
        )

    assert state["intent"] == "event_analysis"
    assert state["symbols"] == ["ONGC"]
    assert state["retry_count"] == 1
    assert state["verification_passed"] is True
    assert "Verified Facts" in state["final_answer"]
    assert any("Tool: get_stock_price" in c for c in state["citations"])
