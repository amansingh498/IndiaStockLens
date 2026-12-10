from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.config import get_settings
from app.services.research_agent import ResearchResponse, run_research_query

router = APIRouter(tags=["research"])


class ResearchRequest(BaseModel):
    query: str = Field(..., min_length=3, max_length=1000)


@router.post("/research", response_model=ResearchResponse)
async def research(payload: ResearchRequest) -> ResearchResponse:
    settings = get_settings()
    if not settings.gemini_api_key:
        raise HTTPException(
            status_code=503,
            detail="GEMINI_API_KEY is not configured for LLM research.",
        )
    return await run_research_query(query=payload.query.strip(), settings=settings)
