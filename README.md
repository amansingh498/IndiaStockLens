# IndiaStockLens

IndiaStockLens is an equity research and risk-intelligence platform for Indian retail investors. It combines live market, financial, corporate-action, and regulatory data into a structured stock due-diligence brief through a FastAPI backend and React dashboard.

## Current Report

The current implementation provides:

- A FastAPI analysis API with `GET /health` and `GET /analyze/{ticker}`.
- Concurrent data collection from Yahoo Finance, NSE India, Screener.in, and SEBI.
- Normalization and scoring for price data, filings, regulatory events, data confidence, investment attractiveness, and regulatory risk.
- Source health reporting, request timeouts, partial-failure handling, response caching, and deterministic research briefs.
- A React/Vite dashboard with ticker search, live price data, score breakdowns, regulatory watch, company events, news, and source-status views.
- A PostgreSQL/SQLAlchemy persistence foundation for stocks, daily OHLCV prices, quarterly financials, and analysis snapshots; historical query routes are implemented as the next integration layer.

The external data sources supply raw evidence; the application normalizes and scores that evidence before presenting it to the user. Gemini support is optional and is intended for explanation, not as the core scoring engine.

## Architecture

```text
Yahoo Finance / NSE / Screener.in / SEBI
                    |
             Async data ingestion
                    |
       Normalization, scoring, caching
                    |
       FastAPI analysis and history APIs
                    |
              React dashboard
```

## Local App

### Backend

```bash
cd backend
python -m venv .venv
.venv\\Scripts\\activate
pip install -r requirements.txt
copy .env.example .env
uvicorn app.main:app --reload --port 8001
```

The backend exposes:

```text
GET /health
GET /analyze/{ticker}
```

No paid API keys are required for the current public data sources. Optional Gemini configuration is available through the backend environment settings.

### Frontend

```bash
cd frontend
npm install
npm run dev
```

Open `http://127.0.0.1:5173`.

### PostgreSQL

Start the local database with Docker Compose:

```bash
docker compose up -d db
```

The default development connection is:

```text
postgresql+asyncpg://indiastocklens:localdev@localhost:5432/indiastocklens
```

## Planned Direction

The next phase, described in [plan.txt](plan.txt), is to evolve the current due-diligence pipeline into a quantitative research platform:

1. Add a fundamentals engine covering revenue and EPS growth, ROE, ROCE, margins, debt-to-equity, free cash flow, valuation, and earnings consistency.
2. Add technical indicators and signals including SMA, RSI, MACD, Bollinger Bands, ATR, volatility, momentum, and drawdown.
3. Train and evaluate a measurable 30-day downside-risk model, such as `P(loss > 5%)`, with walk-forward validation and ROC-AUC, precision, and recall reporting.
4. Add portfolio analytics for volatility, beta, Sharpe ratio, maximum drawdown, sector concentration, correlation, VaR, and CVaR.
5. Add stock comparison, event/news classification, historical backtesting, and an LLM explanation layer over deterministic signals and model outputs.

See [backend/README.md](backend/README.md) for backend-specific setup and deployment details.
