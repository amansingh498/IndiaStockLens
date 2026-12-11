from operator import add
from typing import Annotated, Any, Literal, TypedDict

QueryIntent = Literal["deep_dive", "comparison", "event_analysis", "document_qa"]


class ResearchState(TypedDict, total=False):
    query: str
    intent: QueryIntent
    symbols: list[str]
    plan: list[dict[str, Any]]
    tool_results: Annotated[list[dict[str, Any]], add]
    rag_passages: Annotated[list[dict[str, Any]], add]
    draft_answer: str
    verification_passed: bool
    verification_notes: str
    retry_count: int
    final_answer: str
    citations: list[str]
    token_usage: dict[str, int]
