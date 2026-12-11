import asyncio
import logging
from typing import Any

from google import genai
from google.genai import types
from pydantic import BaseModel, Field

from app.config import Settings
from app.tools import RESEARCH_TOOLS

logger = logging.getLogger(__name__)

_SYSTEM_PROMPT = (
    "You are IndiaStockLens, an AI financial research agent for Indian equities (NSE/BSE). "
    "Use the provided tools to gather live prices, financial metrics, returns, news, and corporate announcements "
    "before answering. Never fabricate numbers or filings. Cite the tools/sources you used in your analysis."
)


class ToolCallRecord(BaseModel):
    name: str
    arguments: dict[str, Any] = Field(default_factory=dict)
    status: str = "ok"
    result: dict[str, Any] = Field(default_factory=dict)


class ResearchResponse(BaseModel):
    query: str
    answer: str
    intent: str | None = None
    verification_passed: bool | None = None
    citations: list[str] = Field(default_factory=list)
    tool_calls: list[ToolCallRecord] = Field(default_factory=list)
    token_usage: dict[str, int] = Field(default_factory=dict)
    model: str


_TOOL_REGISTRY = {fn.__name__: fn for fn in RESEARCH_TOOLS}


async def _execute_tool_call(name: str, args: dict[str, Any]) -> ToolCallRecord:
    """Execute a single registered research tool and capture its structured result."""
    fn = _TOOL_REGISTRY.get(name)
    if fn is None:
        return ToolCallRecord(
            name=name,
            arguments=args,
            status="error",
            result={"error": f"Unknown tool '{name}'."},
        )
    try:
        output = await fn(**args)
        return ToolCallRecord(name=name, arguments=args, status="ok", result=output)
    except Exception as exc:
        logger.warning("Tool %s failed with args %s: %s", name, args, exc)
        return ToolCallRecord(
            name=name,
            arguments=args,
            status="error",
            result={"error": str(exc)},
        )


def _create_genai_client(api_key: str) -> genai.Client:
    return genai.Client(api_key=api_key)


async def run_research_query(query: str, settings: Settings) -> ResearchResponse:
    """Run a multi-step Gemini tool-calling loop for a financial research query."""
    if not settings.gemini_api_key:
        raise ValueError("GEMINI_API_KEY is not configured.")

    client = _create_genai_client(settings.gemini_api_key)
    config = types.GenerateContentConfig(
        system_instruction=_SYSTEM_PROMPT,
        tools=RESEARCH_TOOLS,
        temperature=0.2,
    )
    contents: list[Any] = [types.Content(role="user", parts=[types.Part.from_text(text=query)])]
    recorded_calls: list[ToolCallRecord] = []

    for _ in range(settings.agent_max_steps):
        response = await client.aio.models.generate_content(
            model=settings.gemini_model,
            contents=contents,
            config=config,
        )
        candidate = response.candidates[0] if getattr(response, "candidates", None) else None
        if candidate and candidate.content:
            contents.append(candidate.content)

        function_calls = getattr(response, "function_calls", None) or []
        if not function_calls:
            answer = (getattr(response, "text", None) or "").strip()
            return ResearchResponse(
                query=query,
                answer=answer or "No response generated.",
                tool_calls=recorded_calls,
                model=settings.gemini_model,
            )

        results = await asyncio.gather(
            *(
                _execute_tool_call(call.name, dict(call.args or {}))
                for call in function_calls
            )
        )
        recorded_calls.extend(results)

        response_parts = [
            types.Part.from_function_response(name=rec.name, response=rec.result)
            for rec in results
        ]
        contents.append(types.Content(role="user", parts=response_parts))

    return ResearchResponse(
        query=query,
        answer="Reached maximum tool-calling steps before completing synthesis.",
        tool_calls=recorded_calls,
        model=settings.gemini_model,
    )
