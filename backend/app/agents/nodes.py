import asyncio
import json
import re
from typing import Any

from google import genai
from google.genai import types

from app.agents.prompts import ANALYSIS_PROMPT, CLASSIFIER_PROMPT, VERIFIER_PROMPT
from app.agents.state import QueryIntent, ResearchState
from app.config import Settings
from app.tools import (
    calculate_returns,
    compare_companies,
    get_annual_reports,
    get_company_news,
    get_corporate_announcements,
    get_financial_metrics,
    get_stock_price,
)

_TOOL_MAP = {
    "get_stock_price": get_stock_price,
    "get_financial_metrics": get_financial_metrics,
    "calculate_returns": calculate_returns,
    "compare_companies": compare_companies,
    "get_company_news": get_company_news,
    "get_corporate_announcements": get_corporate_announcements,
    "get_annual_reports": get_annual_reports,
}

_STOPWORDS = {
    "WHY", "DID", "THE", "AND", "FOR", "WITH", "WHAT", "TODAY", "RECENT",
    "COMPARE", "ANALYSE", "ANALYZE", "FALL", "RISE", "STOCK", "PRICE",
    "INR", "NSE", "BSE", "REPORT", "ANNUAL", "RISKS", "MAJOR", "ITS",
}


def _create_genai_client(api_key: str) -> genai.Client:
    return genai.Client(api_key=api_key)


def _merge_usage(existing: dict[str, int] | None, resp: Any) -> dict[str, int]:
    """Accumulate Gemini prompt/output/total token counts from response.usage_metadata."""
    base = dict(existing or {"prompt_tokens": 0, "output_tokens": 0, "total_tokens": 0})
    meta = getattr(resp, "usage_metadata", None)
    if meta is not None:
        base["prompt_tokens"] += int(getattr(meta, "prompt_token_count", 0) or 0)
        base["output_tokens"] += int(getattr(meta, "candidates_token_count", 0) or 0)
        base["total_tokens"] += int(getattr(meta, "total_token_count", 0) or 0)
    return base


def _parse_json_response(raw_text: str) -> dict[str, Any]:
    cleaned = raw_text.strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", cleaned, flags=re.DOTALL).strip()
    return json.loads(cleaned)


def _heuristic_classify(query: str) -> tuple[QueryIntent, list[str]]:
    lower = query.lower()
    if any(word in lower for word in ("why did", "fall", "drop", "surge", "jump", "crash", "today")):
        intent: QueryIntent = "event_analysis"
    elif any(word in lower for word in ("compare", " vs ", "versus")):
        intent = "comparison"
    elif any(word in lower for word in ("annual report", "transcript", "filing", "presentation")):
        intent = "document_qa"
    else:
        intent = "deep_dive"

    candidates = re.findall(r"\b[A-Z]{2,12}\b", query)
    symbols = [c for c in candidates if c not in _STOPWORDS]
    return intent, list(dict.fromkeys(symbols))[:5]


async def classify_query(state: ResearchState, settings: Settings) -> dict[str, Any]:
    """Classify research intent and extract target NSE ticker symbols."""
    query = state["query"]
    if not settings.gemini_api_key:
        intent, symbols = _heuristic_classify(query)
        return {"intent": intent, "symbols": symbols}

    try:
        client = _create_genai_client(settings.gemini_api_key)
        resp = await client.aio.models.generate_content(
            model=settings.gemini_model,
            contents=query,
            config=types.GenerateContentConfig(
                system_instruction=CLASSIFIER_PROMPT,
                response_mime_type="application/json",
                temperature=0.0,
            ),
        )
        parsed = _parse_json_response(resp.text or "{}")
        intent = parsed.get("intent", "deep_dive")
        if intent not in ("deep_dive", "comparison", "event_analysis", "document_qa"):
            intent = "deep_dive"
        symbols = [str(s).strip().upper() for s in parsed.get("symbols", []) if str(s).strip()]
        if not symbols:
            _, symbols = _heuristic_classify(query)
        return {
            "intent": intent,
            "symbols": symbols[:5],
            "token_usage": _merge_usage(state.get("token_usage"), resp),
        }
    except Exception:
        intent, symbols = _heuristic_classify(query)
        return {"intent": intent, "symbols": symbols}


def plan_research(state: ResearchState) -> dict[str, Any]:
    """Build a parallel tool-execution plan based on classified intent and symbols."""
    intent = state.get("intent", "deep_dive")
    symbols = state.get("symbols", [])
    query = state["query"]
    plan: list[dict[str, Any]] = []

    if not symbols:
        return {"plan": plan}

    if intent == "comparison" and len(symbols) >= 2:
        plan.append({"tool": "compare_companies", "args": {"symbols": symbols}})
        for sym in symbols:
            plan.append({"tool": "get_company_news", "args": {"symbol": sym, "limit": 5}})
    elif intent == "event_analysis":
        for sym in symbols:
            plan.extend(
                [
                    {"tool": "get_stock_price", "args": {"symbol": sym}},
                    {"tool": "calculate_returns", "args": {"symbol": sym, "period": "5d"}},
                    {"tool": "get_company_news", "args": {"symbol": sym, "limit": 8}},
                    {"tool": "get_corporate_announcements", "args": {"symbol": sym}},
                ]
            )
    elif intent == "document_qa":
        for sym in symbols:
            plan.extend(
                [
                    {"tool": "get_annual_reports", "args": {"symbol": sym, "query": query}},
                    {"tool": "get_financial_metrics", "args": {"symbol": sym}},
                ]
            )
    else:
        for sym in symbols:
            plan.extend(
                [
                    {"tool": "get_stock_price", "args": {"symbol": sym}},
                    {"tool": "get_financial_metrics", "args": {"symbol": sym}},
                    {"tool": "calculate_returns", "args": {"symbol": sym, "period": "3mo"}},
                    {"tool": "get_company_news", "args": {"symbol": sym, "limit": 5}},
                    {"tool": "get_corporate_announcements", "args": {"symbol": sym}},
                    {"tool": "get_annual_reports", "args": {"symbol": sym, "query": query}},
                ]
            )
    return {"plan": plan}


async def _run_step(step: dict[str, Any]) -> dict[str, Any]:
    name = step["tool"]
    args = step.get("args", {})
    fn = _TOOL_MAP.get(name)
    if fn is None:
        return {"name": name, "arguments": args, "status": "error", "result": {"error": f"Unknown tool '{name}'."}}
    try:
        result = await fn(**args)
        return {"name": name, "arguments": args, "status": "ok", "result": result}
    except Exception as exc:
        return {"name": name, "arguments": args, "status": "error", "result": {"error": str(exc)}}


async def execute_tools(state: ResearchState) -> dict[str, Any]:
    """Execute planned financial tools and RAG retrieval concurrently."""
    plan = state.get("plan", [])
    if not plan:
        return {"tool_results": [], "rag_passages": []}

    results = await asyncio.gather(*(_run_step(step) for step in plan))
    rag_passages: list[dict[str, Any]] = []
    for rec in results:
        if rec["name"] == "get_annual_reports" and rec["status"] == "ok":
            rag_passages.extend(rec["result"].get("passages", []))

    return {"tool_results": list(results), "rag_passages": rag_passages}


async def analyze_findings(state: ResearchState, settings: Settings) -> dict[str, Any]:
    """Synthesize a structured, citation-backed research draft from gathered evidence."""
    if not settings.gemini_api_key:
        raise ValueError("GEMINI_API_KEY is not configured.")

    evidence_payload = {
        "query": state["query"],
        "intent": state.get("intent", "deep_dive"),
        "symbols": state.get("symbols", []),
        "tool_results": state.get("tool_results", []),
        "rag_passages": state.get("rag_passages", []),
        "verification_notes": state.get("verification_notes", ""),
    }
    client = _create_genai_client(settings.gemini_api_key)
    resp = await client.aio.models.generate_content(
        model=settings.gemini_model,
        contents=json.dumps(evidence_payload, default=str),
        config=types.GenerateContentConfig(
            system_instruction=ANALYSIS_PROMPT,
            temperature=0.2,
        ),
    )
    return {
        "draft_answer": (resp.text or "").strip(),
        "token_usage": _merge_usage(state.get("token_usage"), resp),
    }


async def verify_findings(state: ResearchState, settings: Settings) -> dict[str, Any]:
    """Verify that the draft answer is grounded in tool outputs and RAG citations."""
    retry_count = state.get("retry_count", 0)
    draft = state.get("draft_answer", "")
    if not draft:
        return {
            "verification_passed": False,
            "verification_notes": "Draft answer was empty.",
            "retry_count": retry_count + 1,
        }

    if not settings.gemini_api_key:
        return {"verification_passed": True, "verification_notes": "", "retry_count": retry_count}

    try:
        client = _create_genai_client(settings.gemini_api_key)
        payload = {
            "query": state["query"],
            "draft_answer": draft,
            "tool_results": state.get("tool_results", []),
            "rag_passages": state.get("rag_passages", []),
        }
        resp = await client.aio.models.generate_content(
            model=settings.gemini_model,
            contents=json.dumps(payload, default=str),
            config=types.GenerateContentConfig(
                system_instruction=VERIFIER_PROMPT,
                response_mime_type="application/json",
                temperature=0.0,
            ),
        )
        parsed = _parse_json_response(resp.text or '{"passed": true, "notes": ""}')
        passed = bool(parsed.get("passed", True))
        notes = str(parsed.get("notes", "")).strip()
        return {
            "verification_passed": passed,
            "verification_notes": notes,
            "retry_count": retry_count if passed else retry_count + 1,
            "token_usage": _merge_usage(state.get("token_usage"), resp),
        }
    except Exception:
        return {"verification_passed": True, "verification_notes": "", "retry_count": retry_count}


def finalize_report(state: ResearchState) -> dict[str, Any]:
    """Extract final answer and deduplicated citations from tool and RAG results."""
    citations: list[str] = []
    for passage in state.get("rag_passages", []):
        cit = passage.get("citation")
        if cit:
            citations.append(cit)
    for rec in state.get("tool_results", []):
        if rec.get("status") == "ok":
            citations.append(f"Tool: {rec['name']}({rec.get('arguments', {})})")

    return {
        "final_answer": state.get("draft_answer", "") or "No research output generated.",
        "citations": list(dict.fromkeys(citations)),
    }
