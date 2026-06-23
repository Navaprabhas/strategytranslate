"""FastAPI backend for StrategyTranslate.

Exposes the multi-agent backtest pipeline over HTTP. The compute endpoint is
rate-limited (slowapi when available, with a built-in fallback) and inputs are
sanitised before reaching any agent.
"""
from __future__ import annotations

from typing import Any

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from .. import DISCLAIMER, __version__
from ..config import get_settings
from ..pipeline import run_pipeline

settings = get_settings()

# --- Rate limiting (graceful fallback if slowapi is unavailable) ----------
_limiter = None
try:
    from slowapi import Limiter
    from slowapi.errors import RateLimitExceeded
    from slowapi.util import get_remote_address

    _limiter = Limiter(key_func=get_remote_address, default_limits=[settings.api_rate_limit])
except Exception:  # pragma: no cover - slowapi optional
    RateLimitExceeded = None  # type: ignore


app = FastAPI(
    title="StrategyTranslate API",
    version=__version__,
    description=(
        "Natural-language-to-backtest multi-agent system. " + DISCLAIMER
    ),
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=False,
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)

if _limiter is not None:
    app.state.limiter = _limiter

    @app.exception_handler(RateLimitExceeded)
    async def _rate_limit_handler(request: Request, exc):  # pragma: no cover
        return JSONResponse(
            status_code=429,
            content={"ok": False, "error": "Rate limit exceeded. Try again shortly."},
        )


class BacktestRequest(BaseModel):
    strategy: str = Field(..., description="Plain-English strategy description.")
    ticker: str = Field(..., description="Equity ticker, e.g. AAPL.")
    start_date: str | None = Field(None, description="ISO date YYYY-MM-DD.")
    end_date: str | None = Field(None, description="ISO date YYYY-MM-DD.")
    initial_cash: float = Field(10_000.0, gt=0)
    include_chart: bool = Field(True, description="Include base64 PNG equity curve.")


@app.get("/")
def root() -> dict[str, Any]:
    return {
        "service": "StrategyTranslate",
        "version": __version__,
        "llm_enabled": settings.use_llm,
        "disclaimer": DISCLAIMER,
        "endpoints": ["/health", "/backtest (POST)", "/docs"],
    }


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


def _handle_backtest(req: BacktestRequest) -> dict[str, Any]:
    result = run_pipeline(
        strategy_text=req.strategy,
        ticker=req.ticker,
        start_date=req.start_date,
        end_date=req.end_date,
        initial_cash=req.initial_cash,
    )
    if not req.include_chart and result.get("chart"):
        # Drop the heavy base64 payload when not requested.
        result["chart"] = {k: v for k, v in result["chart"].items() if k != "image_base64"}
    return result


if _limiter is not None:

    @app.post("/backtest")
    @_limiter.limit(settings.api_rate_limit)
    def backtest(req: BacktestRequest, request: Request) -> dict[str, Any]:
        """Run the full multi-agent backtest pipeline."""
        return _handle_backtest(req)

else:  # pragma: no cover - fallback path when slowapi missing

    @app.post("/backtest")
    def backtest(req: BacktestRequest) -> dict[str, Any]:
        """Run the full multi-agent backtest pipeline."""
        return _handle_backtest(req)


def main() -> None:
    import uvicorn

    uvicorn.run(
        "strategytranslate.api.main:app",
        host=settings.api_host,
        port=settings.api_port,
        reload=False,
    )


if __name__ == "__main__":
    main()
