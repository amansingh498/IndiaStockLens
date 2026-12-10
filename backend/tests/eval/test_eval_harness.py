import time
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from app.agents.graph import run_research_graph
from app.config import Settings
from tests.eval.metrics import (
    compute_citation_accuracy,
    compute_retrieval_mrr,
    compute_tool_success_rate,
    estimate_query_cost_usd,
)


async def test_eval_golden_research_benchmarks() -> None:
    scenarios = [
        {
            "query": "Why did ONGC fall 4% today?",
            "classifier_json": '{"intent": "event_analysis", "symbols": ["ONGC"]}',
            "draft": "**Verified Facts**: ONGC fell 4.0% [Tool: get_stock_price]. Returns: -4.0% [Tool: calculate_returns]. News [Tool: get_company_news] and filings [Tool: get_corporate_announcements] checked.",
        },
        {
            "query": "Compare TCS and INFY",
            "classifier_json": '{"intent": "comparison", "symbols": ["TCS", "INFY"]}',
            "draft": "TCS vs INFY comparison [Tool: compare_companies]. Recent news [Tool: get_company_news].",
        },
    ]

    mock_tools = {
        "get_stock_price": AsyncMock(return_value={"symbol": "ONGC", "change_percent": -4.0}),
        "calculate_returns": AsyncMock(return_value={"symbol": "ONGC", "total_return_pct": -4.0}),
        "get_company_news": AsyncMock(return_value={"articles": []}),
        "get_corporate_announcements": AsyncMock(return_value={"corporate_actions": []}),
        "compare_companies": AsyncMock(return_value={"symbols": ["TCS", "INFY"], "companies": []}),
    }

    for case in scenarios:
        responses = [
            SimpleNamespace(text=case["classifier_json"]),
            SimpleNamespace(text=case["draft"]),
            SimpleNamespace(text='{"passed": true, "notes": ""}'),
        ]
        fake_client = SimpleNamespace(
            aio=SimpleNamespace(
                models=SimpleNamespace(generate_content=AsyncMock(side_effect=responses))
            )
        )
        start = time.perf_counter()
        with (
            patch("app.agents.nodes._create_genai_client", return_value=fake_client),
            patch.dict("app.agents.nodes._TOOL_MAP", mock_tools),
        ):
            state = await run_research_graph(
                query=case["query"],
                settings=Settings(gemini_api_key="test-key"),
            )
        latency_ms = (time.perf_counter() - start) * 1000.0

        tool_rate = compute_tool_success_rate(state.get("tool_results", []))
        cit_acc = compute_citation_accuracy(state["final_answer"], state.get("citations", []))
        cost = estimate_query_cost_usd(len(case["query"]) * 10, len(state["final_answer"]))

        assert tool_rate == 1.0
        assert cit_acc >= 0.8
        assert latency_ms >= 0.0
        assert cost >= 0.0


def test_eval_retrieval_mrr_metric() -> None:
    hits = [
        {"content": "Unrelated corporate governance note."},
        {"content": "Jio ARPU rose to INR 203 in FY25."},
    ]
    assert compute_retrieval_mrr(hits, ["ARPU", "203"]) == 0.5
    assert compute_retrieval_mrr(hits, ["missing_term"]) == 0.0
