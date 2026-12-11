# IndiaStockLens

IndiaStockLens is an AI-powered financial research and due-diligence platform for Indian equities (NSE/BSE). It combines live market data, corporate filings, regulatory orders, document-grounded RAG, and a LangGraph research agent through a FastAPI backend and React dashboard.

## Current Capabilities

- **Deterministic Due-Diligence API (`GET /analyze/{ticker}`)**: Concurrent ingestion from Yahoo Finance, NSE India, Screener.in, and SEBI with normalization, scoring, caching, and source-health reporting.
- **LangGraph AI Research Agent (`POST /research`)**: Multi-step workflow (`classify` -> `plan` -> `execute_tools` -> `analyze` -> `verify` -> `finalize`) with async financial/news/comparison tools, event analysis, verification retries, and source citations.
- **Document RAG Pipeline (`POST /documents/ingest`, `POST /documents/search`)**: PDF and text chunking with page/section metadata, Gemini embeddings, and PostgreSQL + `pgvector` similarity search.
- **Enterprise OData v4 Integration (`GET /integrations/odata/{entity_set}`)**: Async OData v4 REST client supporting `$filter`, `$select`, `$top`, and `$orderby`.
- **React/Vite Dashboard**: Ticker due-diligence view alongside an interactive AI Financial Research Agent panel displaying intent, verification status, tool traces, and citations.

## Architecture

```text
Yahoo Finance / NSE / Screener.in / SEBI / OData v4 / PDFs (pgvector)
                               |
                Async Tools & RAG Retrieval
                               |
         LangGraph Agent (Classify -> Plan -> Analyze -> Verify)
                               |
                  FastAPI REST & Research APIs
                               |
                        React Dashboard
```

## Local Setup

### 1. PostgreSQL + pgvector

```bash
docker compose up -d db
```

Default connection string:

```text
postgresql+asyncpg://indiastocklens:localdev@localhost:5433/indiastocklens
```

### 2. Backend

```bash
cd backend
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements-dev.txt
copy .env.example .env
uvicorn app.main:app --reload --port 8001
```

Set `GEMINI_API_KEY` in `backend/.env` to enable `POST /research`, `POST /documents/ingest`, and `POST /documents/search`.

#### Backend Endpoints

```text
GET  /health
GET  /analyze/{ticker}
POST /research
POST /documents/ingest
POST /documents/search
GET  /integrations/odata/{entity_set}
```

#### Backend Docker

```bash
cd backend
docker build -t indiastocklens-backend .
docker run --env-file .env -p 8001:8000 indiastocklens-backend
```

### 3. Frontend

```bash
cd frontend
npm install
npm run dev
```

Open `http://127.0.0.1:5173`.

### 4. Tests & Evaluation

```bash
cd backend
.\.venv\Scripts\python.exe -m pytest -v
.\.venv\Scripts\python.exe -m eval.live_benchmark
```

## Engineering Evidence & Measured Verification

All claims below reflect checks executed against the current codebase:

- **Automated Test Suite (`backend/tests/`)**: `30 passed` via `pytest` covering API endpoints (`test_api.py`, `test_documents.py`, `test_research.py`, `test_integrations.py`), async financial/news tools (`test_tools.py`), `pgvector` chunking/citation retrieval (`test_rag.py`), LangGraph routing/verification retries (`test_agents.py`), NSE source parsing (`test_sources.py`), and evaluation benchmarks (`eval/test_eval_harness.py`) using mocked upstream HTTP/DB/LLM calls.
- **Evaluation Harness Metrics (`backend/tests/eval/metrics.py`)**:
  - Tool-call success rate: `1.00` (100%)
  - Answer citation accuracy: `1.00` (100%)
  - Retrieval MRR (2-document ranking test): `0.50`
  - Graph orchestration overhead (mocked LLM/tools): `26.05 ms` average
  - Estimated benchmark query cost: `$0.000020` per query
- **Live End-to-End Checks**:
  - `POST /research` (*"Analyse Reliance Industries. What caused its recent price movement? Compare its fundamentals with ONGC and identify major risks."*): `200 OK` with `gemini-3.5-flash-lite` and live market/filing tools.
  - `GET /integrations/odata/Products?top=2` (Northwind OData v4 service): `200 OK`, `2` records returned.
  - `fetch_nse("TCS")` (`www.nseindia.in`): `ok` returning `corporate_actions`, `insider_trading`, and `board_meetings`.
- **Live Benchmark Suite ([`backend/eval/live_benchmark.py`](backend/eval/live_benchmark.py), full tables in [`eval/RESULTS.md`](eval/RESULTS.md))**:
  - **`/analyze` across Nifty 50**: Cold concurrent `p50 = 6865.3 ms` / `p95 = 7703.7 ms` vs. Sequential baseline `p50 = 9424.5 ms` / `p95 = 10963.7 ms` vs. Cached `p50 = 0.36 ms` / `p95 = 0.467 ms`; per-source success rates: `yahoo_finance` `98.0%`, `nse` `98.0%`, `sebi` `100.0%`, `screener` `98.0%`.
  - **`/research` (25 real queries)**: `11/25` succeeded under free-tier rate limits, `100.0%` (`50/50`) tool-call success rate, `p50 = 14371.5 ms`, `p95 = 24759.0 ms`, `277,633` prompt / `12,915` output tokens (`$0.032929` total, `$0.001317` avg/query).
  - **RAG on ingested real filings (6 Nifty filings, 30 hand-labelled questions, `pgvector` + `gemini-embedding-001`)**: `Hit@5 = 73.3%`, `MRR = 0.7333`, `Citation accuracy = 100.0%`.
- **Frontend Production Build**: `npm run build` (`vite build`) succeeded cleanly (`dist/index.html`, CSS, and JS bundles).
