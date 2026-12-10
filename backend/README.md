# IndiaStockLens Backend

FastAPI backend for Indian equity due diligence, LangGraph AI financial research, `pgvector` document RAG, and OData v4 integration.

## Local Setup

```bash
cd backend
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements-dev.txt
copy .env.example .env
```

Public due-diligence sources (`yfinance`, NSE India, Screener.in, SEBI) require no paid API keys. Set `GEMINI_API_KEY` in `.env` for the LangGraph research agent and RAG embeddings.

## Run API

```bash
uvicorn app.main:app --reload --port 8001
```

## Endpoints

```text
GET  /health
GET  /analyze/{ticker}
POST /research
POST /documents/ingest
POST /documents/search
GET  /integrations/odata/{entity_set}
```

## Tests

```bash
.\.venv\Scripts\python.exe -m pytest -v
```

## Docker

```bash
docker build -t indiastocklens-backend .
docker run --env-file .env -p 8001:8000 indiastocklens-backend
```
