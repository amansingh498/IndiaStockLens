from typing import Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.agents.graph import run_research_graph
from app.config import get_settings
from app.services.research_agent import ResearchResponse, ToolCallRecord, run_research_query

router = APIRouter(tags=["research"])


class ResearchRequest(BaseModel):
    query: str = Field(..., min_length=3, max_length=1000)
    mode: Literal["graph", "tool_loop"] = "graph"


@router.post("/research", response_model=ResearchResponse)
async def research(payload: ResearchRequest) -> ResearchResponse:
    settings = get_settings()
    if not settings.gemini_api_key:
        raise HTTPException(
            status_code=503,
            detail="GEMINI_API_KEY is not configured for LLM research.",
        )

    cleaned_query = payload.query.strip()
    try:
        if payload.mode == "tool_loop":
            return await run_research_query(query=cleaned_query, settings=settings)

        state = await run_research_graph(query=cleaned_query, settings=settings)
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Research agent failed: {exc}") from exc
    tool_calls = [
        ToolCallRecord(
            name=rec.get("name", "unknown"),
            arguments=rec.get("arguments", {}),
            status=rec.get("status", "ok"),
            result=rec.get("result", {}),
        )
        for rec in state.get("tool_results", [])
    ]
    return ResearchResponse(
        query=cleaned_query,
        answer=state.get("final_answer", ""),
        intent=state.get("intent"),
        verification_passed=state.get("verification_passed"),
        citations=state.get("citations", []),
        tool_calls=tool_calls,
        token_usage=state.get("token_usage", {}),
        model=settings.gemini_model,
    )
