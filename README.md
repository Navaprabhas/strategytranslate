# StrategyTranslate

**Natural-Language-to-Backtest Multi-Agent System**

Describe a trading strategy in plain English, and a pipeline of specialized AI
agents translates it into executable logic, backtests it against historical
market data, computes performance metrics, and returns a visual report.

> **Educational simulation only. Not financial advice.**

**Live demo:** `https://<your-cloud-run-service>-uc.a.run.app`  *(placeholder — replace after deploying)*

---

## 1. Problem statement

Backtesting a trading idea normally requires writing code: pulling price data,
implementing indicators, wiring up entry/exit logic, and computing performance
statistics. That puts experimentation out of reach for people who can describe a
strategy in words but don't code.

StrategyTranslate makes backtesting **conversational**. You type:

> "Buy when the 50-day moving average crosses above the 200-day moving average.
> Sell when RSI goes above 70."

...and get back structured rules, a trade log, performance metrics (total
return, Sharpe ratio, max drawdown, win rate), an equity-curve chart vs.
buy-and-hold, and a plain-language summary.

---

## 2. Architecture

A root **Orchestrator** routes the request sequentially through five
specialized agents. All market-data and compute operations are exposed as **MCP
tools** — agents never call data/backtest code directly.

```
                         ┌───────────────────────────────────────────────┐
                         │              Orchestrator Agent                │
                         │  (sequential routing + error handling + merge) │
                         └───────────────────────────────────────────────┘
                                            │
        ┌───────────────┬───────────────────┼───────────────────┬───────────────┐
        ▼               ▼                   ▼                   ▼               ▼
 ┌────────────┐  ┌────────────┐     ┌────────────┐      ┌────────────┐  ┌────────────┐
 │  Guardrail │→ │ Translator │→ →  │  Backtest  │ → →   │  Metrics   │→ │   Report   │
 │ (security) │  │ NL → rules │     │ MCP tools  │       │ stats vs   │  │ chart +    │
 │ runs FIRST │  │  JSON      │     │ data+sim   │       │ buy & hold │  │ summary    │
 └────────────┘  └────────────┘     └─────┬──────┘      └────────────┘  └────────────┘
                                          │ calls
                                          ▼
                         ┌───────────────────────────────────────┐
                         │              MCP Server                │
                         │  get_historical_data  (yfinance)       │
                         │  compute_indicators   (SMA/EMA/RSI/MACD)│
                         │  run_backtest         (rules engine)   │
                         └───────────────────────────────────────┘

 Surfaces:  CLI (Typer)  ·  REST API (FastAPI)  ·  Web demo (static HTML)
```

**Design choices**

- **Runs without an API key.** When `GOOGLE_API_KEY` is unset, the Translator
  and Guardrail use a deterministic rule-based engine, and data falls back to a
  synthetic series if `yfinance` is offline. Set the key to enable LLM-backed
  Google ADK agents. Either way the full pipeline works.
- **Single source of truth.** `core/` holds the real logic; the MCP tools and
  the agents both call it, so the CLI, API, and standalone MCP server stay
  consistent.
- **Backtest engine.** A transparent, vectorised, long-only pandas/numpy engine
  drives the data-derived rule set. This was chosen over generating dynamic
  `backtrader` Strategy classes from arbitrary LLM output, which is fragile and
  hard to test. `vectorbt`/`backtrader` can be swapped in behind the same
  `run_backtest` tool interface.

---

## 3. Agent roles

| Agent | Responsibility |
|-------|----------------|
| **Orchestrator** | Receives the raw request, routes Guardrail → Translator → Backtest → Metrics → Report, handles downstream errors, merges the final structured response. |
| **Guardrail** (security) | Runs **first**. Validates the input is a trading-strategy description (not prompt/code injection or unrelated content), rejects real-money buy/sell advice requests, and enforces the disclaimer. Fail-closed. |
| **Translator** | Converts plain English into structured JSON rules (`entry_conditions`, `exit_conditions`, `indicators_required`). Supports SMA/EMA, RSI, MACD, price crossovers, volume conditions. Asks for clarification instead of guessing when ambiguous. |
| **Backtest** | Calls the MCP `get_historical_data` then `run_backtest` tools and returns the raw trade log. |
| **Metrics** | Computes total return, Sharpe, max drawdown, win rate, trade count, avg win/loss, and a buy-and-hold comparison. |
| **Report** | Renders the equity-curve chart (strategy vs. buy-and-hold) and writes a 3–5 sentence plain-language summary. |

---

## 4. MCP server

The MCP server (`strategytranslate/mcp_server/server.py`) exposes three
rate-limited tools:

- `get_historical_data(ticker, start_date, end_date) -> OHLCV` — yfinance source.
- `run_backtest(rules, ohlcv_data, initial_cash) -> trade_log + equity_curve`.
- `compute_indicators(ohlcv_data, indicators) -> indicator_series` — SMA, EMA, RSI, MACD.

Run it standalone (stdio transport):

```bash
python -m strategytranslate.mcp_server.server
```

Register it with an MCP client using `mcp.example.json`.

---

## 5. Setup

### Local (Python 3.10+)

```bash
python -m venv .venv
# Windows:  .venv\Scripts\activate
# macOS/Linux:  source .venv/bin/activate

pip install -r requirements.txt
cp .env.example .env          # optional; add GOOGLE_API_KEY to enable LLM agents
```

> **Optional extras.** `requirements.txt` is the lean core (CLI + API + Streamlit
> + optional Gemini). Install more only if you need it:
> ```bash
> pip install -r requirements-adk.txt   # full google-adk + standalone MCP server
> pip install -r requirements-dev.txt   # pytest + httpx (tests)
> ```
> The app runs without these — it falls back to deterministic rule-based agents.

### Docker

```bash
docker build -t strategytranslate .
docker run -p 8000:8000 strategytranslate
# open http://localhost:8000/docs
```

Or with compose (API on :8000):

```bash
docker compose up --build
```

---

## 6. CLI usage (works locally, no deployment needed)

```bash
# Installed entry point (after `pip install -e .`):
strategytranslate backtest "Buy when the 50-day moving average crosses above the 200-day moving average. Sell when RSI goes above 70." --ticker AAPL --start 2023-01-01 --end 2025-01-01

# Or via module:
python -m strategytranslate.cli.cli backtest "Buy when 20-day EMA crosses above 50-day EMA; sell when RSI above 75" -t MSFT --start 2022-01-01 --end 2024-01-01 --chart artifacts/msft.png

# Machine-readable output:
python -m strategytranslate.cli.cli backtest "..." -t NVDA --json
```

Options: `--ticker/-t`, `--start`, `--end`, `--cash`, `--chart <path>`, `--json`.

---

## 7. REST API

Start it:

```bash
uvicorn strategytranslate.api.main:app --reload
```

`POST /backtest`

```json
{
  "strategy": "Buy when the 50-day SMA crosses above the 200-day SMA; sell when RSI goes above 70.",
  "ticker": "AAPL",
  "start_date": "2023-01-01",
  "end_date": "2025-01-01",
  "initial_cash": 10000,
  "include_chart": true
}
```

Other endpoints: `GET /` (info), `GET /health`, `GET /docs` (interactive).
The compute endpoint is rate-limited (`API_RATE_LIMIT`, default `30/minute`).

### Web demos

Two options:

- **Streamlit app (recommended, all-in-one):** `streamlit run streamlit_app.py`.
  Wraps the pipeline directly — no separate API needed. See §9 for deployment.
- **Static HTML UI:** a dependency-free page in `frontend/` that calls the
  FastAPI backend — see `frontend/README.md`.

---

## 8. Example input and sample output

**Input**

```
Buy when the 50-day moving average crosses above the 200-day moving average.
Sell when RSI goes above 70.
```

**Structured rules (Translator output)**

```json
{
  "entry_conditions": [
    {"left": {"kind": "SMA", "period": 50}, "op": "crosses_above",
     "right": {"kind": "SMA", "period": 200}}
  ],
  "exit_conditions": [
    {"left": {"kind": "RSI", "period": 14}, "op": "greater_than",
     "right": {"value": 70.0}}
  ],
  "indicators_required": [
    {"kind": "SMA", "period": 50}, {"kind": "SMA", "period": 200},
    {"kind": "RSI", "period": 14}
  ],
  "entry_logic": "all", "exit_logic": "any"
}
```

**Metrics (sample)**

| Metric | Strategy | Buy & Hold |
|--------|---------:|-----------:|
| Total return % | 18.06 | 38.87 |
| Sharpe ratio | 1.22 | 0.81 |
| Max drawdown % | -5.93 | -25.09 |
| Win rate % | 100.00 | – |
| Trades | 2 | – |

Plus a `summary` paragraph and a base64 PNG equity curve. Every response carries
the disclaimer.

---

## 9. Deployment

### Option A — Streamlit Community Cloud (recommended for the demo)

The Streamlit app (`streamlit_app.py`) is the fastest path to a public URL and a
natural fit for this Python/pandas/matplotlib stack.

1. Push this repo to GitHub.
2. Go to [share.streamlit.io](https://share.streamlit.io), pick the repo, and set
   the main file to `streamlit_app.py`.
3. (Optional) In **Advanced settings → Secrets**, add:
   ```toml
   GOOGLE_API_KEY = "your-gemini-key"   # omit to use the rule-based engine
   ALLOW_SYNTHETIC_DATA = "true"
   ```
4. Deploy. Streamlit installs `requirements.txt` automatically.

Run it locally first with `streamlit run streamlit_app.py`.

### Option B — Google Cloud Run (the FastAPI container)

The Docker image reads Cloud Run's injected `$PORT`.

```bash
gcloud run deploy strategytranslate \
  --source . \
  --region us-central1 \
  --allow-unauthenticated \
  --set-env-vars ALLOW_SYNTHETIC_DATA=true
# To enable LLM agents, also pass: --set-env-vars GOOGLE_API_KEY=...,ADK_MODEL=gemini-2.0-flash
```

Copy the printed service URL into the **Live demo** placeholder at the top.

### Note on Vercel

Vercel targets Next.js/JS and is awkward for hosting this Python backend
directly (matplotlib + pandas + yfinance usually exceed serverless function
size/cold-start limits). The supported split is **frontend on Vercel + backend
on Render** — see Option C.

### Option C — Vercel (frontend) + Render (FastAPI backend)

Use this if you specifically want Vercel. The static UI in `frontend/` calls the
API; the API runs on Render via the included `render.yaml` blueprint.

**Backend on Render:**
1. Push to GitHub.
2. Render → **New → Blueprint** → pick this repo. It reads `render.yaml`
   (installs `requirements.txt`, starts `uvicorn`, health-checks `/health`).
3. Note the service URL, e.g. `https://strategytranslate-api.onrender.com`.
4. (Optional) set `GOOGLE_API_KEY` and tighten `API_CORS_ORIGINS` to your Vercel
   origin in the Render dashboard.

**Frontend on Vercel:**
1. Vercel → **Add New → Project** → import the repo.
2. Set **Root Directory** to `frontend`, framework preset **Other** (it's static
   HTML, no build step).
3. Deploy, open the page, and set the **API base URL** field to your Render URL.

> Note: Render's free tier sleeps when idle, so the first request after a pause
> can take ~30–60s to wake. The all-in-one Streamlit option avoids this split
> entirely.

---

## 10. Tests

```bash
pip install -r requirements-dev.txt
pytest -q
```

The suite is deterministic and offline (synthetic data, no LLM).

---

## 11. Security

- No secrets in code: configuration via `.env` (git-ignored) and `.env.example`.
- User text is sanitised (control chars stripped, length-capped) and **never**
  `eval`/`exec`-ed.
- The Guardrail agent is mandatory and runs before translation (fail-closed).
- MCP tool calls and the API compute endpoint are rate-limited.

---

## 12. Project structure

```
strategytranslate/
├── agents/         orchestrator, guardrail, translator, backtest, metrics, report
├── core/           data, indicators, backtest engine, metrics, charting, schema, translate
├── mcp_server/     server.py, client.py, ratelimit.py, tools/
├── api/            FastAPI app (main.py)
├── cli/            Typer CLI (cli.py)
├── config.py       env-driven settings
└── pipeline.py     high-level entry point (sanitises + orchestrates)
tests/              pytest suite
frontend/           optional zero-build web demo (static HTML)
streamlit_app.py    Streamlit web app (all-in-one demo)
Dockerfile · docker-compose.yml · requirements*.txt · mcp.example.json
```

---

## Disclaimer

StrategyTranslate is an **educational backtesting simulator**. It does not
provide financial, investment, or trading advice, makes no guarantees about
accuracy, and must not be used to make real-money decisions. Past simulated
performance does not indicate future results.

**Educational simulation only. Not financial advice.**
