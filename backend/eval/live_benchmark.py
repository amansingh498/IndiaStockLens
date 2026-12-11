"""Live benchmark against real external services (no mocks).

Measures:
1. /analyze latency for 50 Nifty tickers (cold vs cached, plus sequential-fetch baseline) and per-source success rate.
2. 25 real /research queries logging tool-call success, end-to-end latency (p50/p95), and token usage -> cost.
3. RAG on ingested real filings with a hand-labelled 30-question set, reporting hit@5, MRR, and citation accuracy.

Writes results table to <repo_root>/eval/RESULTS.md.
"""

from __future__ import annotations

import argparse
import asyncio
from datetime import datetime, timezone
import json
import math
from pathlib import Path
import sys
import time
from typing import Any

BACKEND_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = BACKEND_DIR.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.agents.graph import run_research_graph  # noqa: E402
from app.config import Settings, get_settings  # noqa: E402
from app.pipeline.analyzer import _ANALYSIS_CACHE, analyze_ticker  # noqa: E402
from app.pipeline.normalization import normalize_ticker  # noqa: E402
from app.rag.ingestion import ingest_document  # noqa: E402
from app.rag.retrieval import retrieve_chunks  # noqa: E402
from app.sources.nse import fetch_nse  # noqa: E402
from app.sources.screener import fetch_screener  # noqa: E402
from app.sources.sebi import fetch_sebi  # noqa: E402
from app.sources.yahoo import fetch_yahoo_finance  # noqa: E402
from eval.datasets import NIFTY_50_TICKERS, RAG_FILING_SYMBOLS, RAG_QA_DATASET, RESEARCH_QUERIES  # noqa: E402

# Approximate Gemini Flash pricing ($0.10 / 1M input tokens, $0.40 / 1M output tokens)
INPUT_COST_PER_M = 0.10
OUTPUT_COST_PER_M = 0.40


def percentile(values: list[float], pct: float) -> float:
    """Compute linear-interpolated percentile from a non-empty list of floats."""
    if not values:
        return 0.0
    ordered = sorted(values)
    rank = (len(ordered) - 1) * (pct / 100.0)
    low = math.floor(rank)
    high = math.ceil(rank)
    if low == high:
        return ordered[low]
    return ordered[low] + (ordered[high] - ordered[low]) * (rank - low)


def compute_cost_usd(prompt_tokens: int, output_tokens: int) -> float:
    return (prompt_tokens * INPUT_COST_PER_M + output_tokens * OUTPUT_COST_PER_M) / 1_000_000.0


async def _fetch_sequential_baseline(ticker: str, settings: Settings) -> float:
    """Fetch all 4 sources sequentially for one ticker and return elapsed ms."""
    resolved = normalize_ticker(ticker)
    t0 = time.perf_counter()
    for fn in (fetch_yahoo_finance, fetch_nse, fetch_sebi, fetch_screener):
        try:
            await asyncio.wait_for(fn(resolved, settings), timeout=settings.optional_source_timeout_seconds)
        except Exception:
            pass
    return (time.perf_counter() - t0) * 1000.0


async def benchmark_analyze(tickers: list[str], settings: Settings) -> dict[str, Any]:
    """Benchmark /analyze cold vs cached and sequential-fetch baseline across Nifty 50."""
    _ANALYSIS_CACHE.clear()
    cold_ms: list[float] = []
    cached_ms: list[float] = []
    seq_ms: list[float] = []
    source_counts: dict[str, dict[str, int]] = {
        name: {"ok": 0, "total": 0} for name in ("yahoo_finance", "nse", "sebi", "screener")
    }

    for idx, symbol in enumerate(tickers, start=1):
        t0 = time.perf_counter()
        resp = await analyze_ticker(symbol, settings)
        cold_ms.append((time.perf_counter() - t0) * 1000.0)

        for src_name, src_res in resp.sources.items():
            if src_name in source_counts:
                source_counts[src_name]["total"] += 1
                if src_res.status == "ok":
                    source_counts[src_name]["ok"] += 1

        t1 = time.perf_counter()
        await analyze_ticker(symbol, settings)
        cached_ms.append((time.perf_counter() - t1) * 1000.0)

        seq_ms.append(await _fetch_sequential_baseline(symbol, settings))
        print(
            f"[analyze {idx}/{len(tickers)}] {symbol}: cold={cold_ms[-1]:.0f}ms "
            f"cached={cached_ms[-1]:.2f}ms seq={seq_ms[-1]:.0f}ms",
            flush=True,
        )

    source_rates = {
        name: (counts["ok"] / counts["total"] if counts["total"] else 0.0)
        for name, counts in source_counts.items()
    }
    return {
        "count": len(tickers),
        "cold_p50_ms": round(percentile(cold_ms, 50), 1),
        "cold_p95_ms": round(percentile(cold_ms, 95), 1),
        "cached_p50_ms": round(percentile(cached_ms, 50), 3),
        "cached_p95_ms": round(percentile(cached_ms, 95), 3),
        "seq_p50_ms": round(percentile(seq_ms, 50), 1),
        "seq_p95_ms": round(percentile(seq_ms, 95), 1),
        "source_counts": source_counts,
        "source_rates": source_rates,
    }


async def benchmark_research(queries: list[str], settings: Settings) -> dict[str, Any]:
    """Benchmark live LangGraph /research queries for tool success, latency, and token cost."""
    if not settings.gemini_api_key:
        return {"status": "skipped", "reason": "GEMINI_API_KEY not configured"}

    latencies_ms: list[float] = []
    total_tool_calls = 0
    ok_tool_calls = 0
    query_ok = 0
    total_prompt_tokens = 0
    total_output_tokens = 0

    for idx, query in enumerate(queries, start=1):
        t0 = time.perf_counter()
        try:
            state = await run_research_graph(query=query, settings=settings)
            elapsed = (time.perf_counter() - t0) * 1000.0
            latencies_ms.append(elapsed)
            query_ok += 1

            calls = state.get("tool_results", [])
            total_tool_calls += len(calls)
            ok_tool_calls += sum(1 for c in calls if c.get("status") == "ok")

            usage = state.get("token_usage", {})
            total_prompt_tokens += int(usage.get("prompt_tokens", 0))
            total_output_tokens += int(usage.get("output_tokens", 0))
            print(
                f"[research {idx}/{len(queries)}] {elapsed:.0f}ms tools={len(calls)} "
                f"tokens={usage.get('total_tokens', 0)}",
                flush=True,
            )
        except Exception as exc:
            elapsed = (time.perf_counter() - t0) * 1000.0
            latencies_ms.append(elapsed)
            print(f"[research {idx}/{len(queries)}] ERROR ({elapsed:.0f}ms): {exc}", flush=True)

    total_cost = compute_cost_usd(total_prompt_tokens, total_output_tokens)
    return {
        "status": "ok",
        "queries_run": len(queries),
        "queries_succeeded": query_ok,
        "total_tool_calls": total_tool_calls,
        "ok_tool_calls": ok_tool_calls,
        "tool_success_rate": round(ok_tool_calls / total_tool_calls, 4) if total_tool_calls else 0.0,
        "p50_ms": round(percentile(latencies_ms, 50), 1),
        "p95_ms": round(percentile(latencies_ms, 95), 1),
        "prompt_tokens": total_prompt_tokens,
        "output_tokens": total_output_tokens,
        "total_cost_usd": round(total_cost, 6),
        "avg_cost_usd": round(total_cost / len(queries), 6) if queries else 0.0,
    }


def _format_real_filing_pages(symbol: str, screener_data: dict[str, Any], nse_data: dict[str, Any]) -> list[tuple[int, str]]:
    """Build structured multi-page filing text from live Screener & NSE responses."""
    overview = screener_data.get("overview", {})
    quarterly = screener_data.get("quarterly", {})
    ca = nse_data.get("corporate_actions", [])[:10]
    bm = nse_data.get("board_meetings", [])[:10]

    page1 = f"Company Overview for {symbol}\n" + json.dumps(overview, indent=2, default=str)
    page2 = f"Quarterly Financial Results for {symbol}\n" + json.dumps(quarterly, indent=2, default=str)
    page3 = (
        f"NSE Corporate Actions and Board Meetings for {symbol}\n"
        f"Corporate Actions:\n{json.dumps(ca, indent=2, default=str)}\n\n"
        f"Board Meetings:\n{json.dumps(bm, indent=2, default=str)}"
    )
    return [(1, page1), (2, page2), (3, page3)]


async def benchmark_rag(
    symbols: list[str],
    qa_pairs: list[dict[str, Any]],
    settings: Settings,
) -> dict[str, Any]:
    """Ingest real live Screener/NSE filings into pgvector and evaluate 30 hand-labelled Q&A pairs."""
    if not settings.gemini_api_key:
        return {"status": "skipped", "reason": "GEMINI_API_KEY not configured"}

    ingested_docs = 0
    try:
        for sym in symbols:
            resolved = normalize_ticker(sym)
            scr_res, nse_res = await asyncio.gather(
                fetch_screener(resolved, settings),
                fetch_nse(resolved, settings),
            )
            scr_data = scr_res.data if scr_res.status == "ok" and isinstance(scr_res.data, dict) else {}
            nse_data = nse_res.data if nse_res.status == "ok" and isinstance(nse_res.data, dict) else {}
            pages = _format_real_filing_pages(resolved.display, scr_data, nse_data)
            res = await ingest_document(
                symbol=resolved.display,
                title=f"{resolved.display} Live Screener & NSE Filing",
                doc_type="filing",
                fiscal_period="Live",
                pages=pages,
                settings=settings,
            )
            ingested_docs += 1
            print(f"[rag ingest] {resolved.display}: {res['chunks_indexed']} chunks", flush=True)
    except Exception as exc:
        return {"status": "blocked", "reason": f"PostgreSQL/pgvector ingestion failed: {exc}"}

    hits_at_5 = 0
    rr_sum = 0.0
    citation_ok = 0

    for idx, item in enumerate(qa_pairs, start=1):
        sym = str(item["symbol"])
        question = str(item["question"])
        expected_terms = [str(t).lower() for t in item["expected_terms"]]

        chunks = await retrieve_chunks(query=question, settings=settings, symbol=sym, top_k=5)
        matched_rank = None
        for rank, ch in enumerate(chunks, start=1):
            content = str(ch.get("content", "")).lower()
            if any(term in content for term in expected_terms):
                matched_rank = rank
                break

        if matched_rank is not None:
            hits_at_5 += 1
            rr_sum += 1.0 / matched_rank

        if chunks and all(ch.get("citation") and ch.get("page_number") for ch in chunks):
            citation_ok += 1

        print(
            f"[rag eval {idx}/{len(qa_pairs)}] {sym}: rank={matched_rank or 'miss'} chunks={len(chunks)}",
            flush=True,
        )

    total = len(qa_pairs)
    return {
        "status": "ok",
        "ingested_docs": ingested_docs,
        "questions": total,
        "hit_at_5": round(hits_at_5 / total, 4) if total else 0.0,
        "mrr": round(rr_sum / total, 4) if total else 0.0,
        "citation_accuracy": round(citation_ok / total, 4) if total else 0.0,
    }


def format_results_markdown(
    analyze_res: dict[str, Any] | None,
    research_res: dict[str, Any] | None,
    rag_res: dict[str, Any] | None,
) -> str:
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    lines = [
        "# IndiaStockLens Live Benchmark Results",
        "",
        f"Measured against live external services (no mocks) on **{now}**.",
        "",
        "## 1. `/analyze` Latency (Nifty 50: Cold vs Cached vs Sequential Baseline)",
        "",
    ]
    if analyze_res:
        lines.extend(
            [
                "| Metric | Cold Concurrent | Cached | Sequential Baseline |",
                "|---|---:|---:|---:|",
                f"| Tickers tested | {analyze_res['count']} | {analyze_res['count']} | {analyze_res['count']} |",
                f"| p50 latency (ms) | {analyze_res['cold_p50_ms']} | {analyze_res['cached_p50_ms']} | {analyze_res['seq_p50_ms']} |",
                f"| p95 latency (ms) | {analyze_res['cold_p95_ms']} | {analyze_res['cached_p95_ms']} | {analyze_res['seq_p95_ms']} |",
                "",
                "### Per-Source Success Rate",
                "",
                "| Source | Succeeded | Total | Success Rate |",
                "|---|---:|---:|---:|",
            ]
        )
        for src, counts in analyze_res["source_counts"].items():
            rate = analyze_res["source_rates"][src] * 100.0
            lines.append(f"| `{src}` | {counts['ok']} | {counts['total']} | {rate:.1f}% |")
        lines.append("")
    else:
        lines.extend(["Skipped.", ""])

    lines.extend(["## 2. `/research` Live Queries (LangGraph + Gemini)", ""])
    if research_res and research_res.get("status") == "ok":
        lines.extend(
            [
                "| Metric | Value |",
                "|---|---:|",
                f"| Queries succeeded | {research_res['queries_succeeded']} / {research_res['queries_run']} |",
                f"| Tool-call success rate | {research_res['tool_success_rate'] * 100:.1f}% ({research_res['ok_tool_calls']}/{research_res['total_tool_calls']}) |",
                f"| End-to-end p50 latency (ms) | {research_res['p50_ms']} |",
                f"| End-to-end p95 latency (ms) | {research_res['p95_ms']} |",
                f"| Total tokens (prompt / output) | {research_res['prompt_tokens']} / {research_res['output_tokens']} |",
                f"| Total cost (USD) | ${research_res['total_cost_usd']:.6f} |",
                f"| Avg cost per query (USD) | ${research_res['avg_cost_usd']:.6f} |",
                "",
            ]
        )
    else:
        reason = research_res.get("reason", "Skipped") if research_res else "Skipped"
        lines.extend([f"Status: **{reason}**", ""])

    lines.extend(["## 3. RAG on Ingested Real Filings (30-Question Set)", ""])
    if rag_res and rag_res.get("status") == "ok":
        lines.extend(
            [
                "| Metric | Value |",
                "|---|---:|",
                f"| Filings ingested | {rag_res['ingested_docs']} |",
                f"| Questions evaluated | {rag_res['questions']} |",
                f"| Hit@5 | {rag_res['hit_at_5'] * 100:.1f}% |",
                f"| MRR | {rag_res['mrr']:.4f} |",
                f"| Citation accuracy | {rag_res['citation_accuracy'] * 100:.1f}% |",
                "",
            ]
        )
    else:
        reason = rag_res.get("reason", "Skipped") if rag_res else "Skipped"
        lines.extend([f"Status: **{reason}**", ""])

    return "\n".join(lines)


async def main() -> None:
    parser = argparse.ArgumentParser(description="Run live IndiaStockLens benchmarks (no mocks).")
    parser.add_argument("--nifty-limit", type=int, default=50)
    parser.add_argument("--research-limit", type=int, default=25)
    parser.add_argument("--skip-analyze", action="store_true")
    parser.add_argument("--skip-research", action="store_true")
    parser.add_argument("--skip-rag", action="store_true")
    args = parser.parse_args()

    settings = get_settings()
    analyze_res = None if args.skip_analyze else await benchmark_analyze(NIFTY_50_TICKERS[: args.nifty_limit], settings)
    research_res = None if args.skip_research else await benchmark_research(RESEARCH_QUERIES[: args.research_limit], settings)
    rag_res = None if args.skip_rag else await benchmark_rag(RAG_FILING_SYMBOLS, RAG_QA_DATASET, settings)

    output_path = REPO_ROOT / "eval" / "RESULTS.md"
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(format_results_markdown(analyze_res, research_res, rag_res), encoding="utf-8")
    print(f"Wrote benchmark results to {output_path}")


if __name__ == "__main__":
    asyncio.run(main())
