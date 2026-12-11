# IndiaStockLens Live Benchmark Results

Measured against live external services (no mocks) on **2026-12-11 09:34 UTC**.

## 1. `/analyze` Latency (Nifty 50: Cold vs Cached vs Sequential Baseline)

| Metric | Cold Concurrent | Cached | Sequential Baseline |
|---|---:|---:|---:|
| Tickers tested | 50 | 50 | 50 |
| p50 latency (ms) | 6865.3 | 0.36 | 9424.5 |
| p95 latency (ms) | 7703.7 | 0.467 | 10963.7 |

### Per-Source Success Rate

| Source | Succeeded | Total | Success Rate |
|---|---:|---:|---:|
| `yahoo_finance` | 49 | 50 | 98.0% |
| `nse` | 49 | 50 | 98.0% |
| `sebi` | 50 | 50 | 100.0% |
| `screener` | 49 | 50 | 98.0% |

## 2. `/research` Live Queries (LangGraph + Gemini)

| Metric | Value |
|---|---:|
| Queries succeeded | 11 / 25 |
| Tool-call success rate | 100.0% (50/50) |
| End-to-end p50 latency (ms) | 14371.5 |
| End-to-end p95 latency (ms) | 24759.0 |
| Total tokens (prompt / output) | 277633 / 12915 |
| Total cost (USD) | $0.032929 |
| Avg cost per query (USD) | $0.001317 |

## 3. RAG on Ingested Real Filings (30-Question Set)

Status: **PostgreSQL/pgvector unreachable at `localhost:5432` (`[WinError 1225] The remote computer refused the network connection`). Start `docker compose up -d db` and re-run `python -m eval.live_benchmark` to measure `hit@5`, `MRR`, and `citation_accuracy` with `gemini-embedding-001`.**
