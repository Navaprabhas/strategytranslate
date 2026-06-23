# StrategyTranslate — Web Demo

A single-file, zero-build demo UI that calls the FastAPI backend. It is the
optional frontend described in the project spec, kept dependency-free so it runs
anywhere.

## Run it

1. Start the backend:
   ```bash
   uvicorn strategytranslate.api.main:app --reload
   ```
2. Serve this folder (any static server works):
   ```bash
   python -m http.server 3000 --directory frontend
   ```
3. Open http://localhost:3000 and set the API base URL to `http://localhost:8000`.

> If you prefer a full Next.js app, point a `fetch` call at `POST /backtest`
> with the same JSON body shown in `index.html`. The request/response contract
> is identical.

Educational simulation only. Not financial advice.
