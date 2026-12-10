from functools import partial
from typing import Any

from langgraph.graph import END, StateGraph

from app.agents.nodes import (
    analyze_findings,
    classify_query,
    execute_tools,
    finalize_report,
    plan_research,
    verify_findings,
)
from app.agents.state import ResearchState
from app.config import Settings


def _route_after_verification(state: ResearchState) -> str:
    if state.get("verification_passed", True) or state.get("retry_count", 0) >= 2:
        return "finalize"
    return "analyze"


def build_research_graph(settings: Settings):
    """Build and compile the multi-step LangGraph financial research workflow."""
    graph = StateGraph(ResearchState)

    graph.add_node("classify", partial(classify_query, settings=settings))
    graph.add_node("plan", plan_research)
    graph.add_node("execute_tools", execute_tools)
    graph.add_node("analyze", partial(analyze_findings, settings=settings))
    graph.add_node("verify", partial(verify_findings, settings=settings))
    graph.add_node("finalize", finalize_report)

    graph.set_entry_point("classify")
    graph.add_edge("classify", "plan")
    graph.add_edge("plan", "execute_tools")
    graph.add_edge("execute_tools", "analyze")
    graph.add_edge("analyze", "verify")
    graph.add_conditional_edges(
        "verify",
        _route_after_verification,
        {"analyze": "analyze", "finalize": "finalize"},
    )
    graph.add_edge("finalize", END)

    return graph.compile()


async def run_research_graph(query: str, settings: Settings) -> dict[str, Any]:
    """Execute the compiled LangGraph workflow for a user research query."""
    compiled = build_research_graph(settings)
    return await compiled.ainvoke({"query": query, "retry_count": 0})
