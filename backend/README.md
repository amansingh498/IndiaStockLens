# IndiaStockLens Backend

Backend data pipeline for Indian stock due diligence briefs.

## Local setup

```bash
cd backend
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env
```

No paid API keys required. All data sources are free:

- **Yahoo Finance** — via `yfinance` Python library
- **NSE India** — direct REST API calls
- **Screener.in** — web scraping (public pages)
- **SEBI** — web scraping (orders/circulars pages)

## Run API

```bash
uvicorn app.main:app --reload --port 8001
```

Endpoints:

```text
GET /health
GET /analyze/{ticker}
```

`GET /analyze/{ticker}` fetches live data from Yahoo Finance (quote, stats),
NSE India (corporate actions, insider trading, board meetings), Screener.in
(company overview, quarterly financials), and SEBI (regulatory orders).

## Docker

```bash
docker build -t indiastocklens-backend .
docker run --env-file .env -p 8001:8000 indiastocklens-backend
```
