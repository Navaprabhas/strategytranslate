"""Typer CLI for StrategyTranslate.

Usage:
    strategytranslate backtest "Buy when the 50-day SMA crosses above the 200-day
        SMA; sell when RSI goes above 70." --ticker AAPL --start 2023-01-01 --end 2025-01-01
"""
from __future__ import annotations

import base64
import json
from typing import Optional

import typer
from rich.console import Console
from rich.panel import Panel
from rich.table import Table

from .. import DISCLAIMER, __version__
from ..pipeline import run_pipeline

app = typer.Typer(
    add_completion=False,
    help="Natural-language-to-backtest multi-agent system. " + DISCLAIMER,
)
console = Console()


def _version_callback(value: bool):
    if value:
        console.print(f"StrategyTranslate {__version__}")
        raise typer.Exit()


@app.callback()
def _main(
    version: bool = typer.Option(
        False, "--version", callback=_version_callback, is_eager=True,
        help="Show version and exit.",
    ),
):
    """StrategyTranslate command line."""


@app.command()
def backtest(
    strategy: str = typer.Argument(..., help="Plain-English strategy description."),
    ticker: str = typer.Option("AAPL", "--ticker", "-t", help="Equity ticker symbol."),
    start: Optional[str] = typer.Option(None, "--start", help="Start date YYYY-MM-DD."),
    end: Optional[str] = typer.Option(None, "--end", help="End date YYYY-MM-DD."),
    cash: float = typer.Option(10_000.0, "--cash", help="Initial capital."),
    chart: Optional[str] = typer.Option(
        None, "--chart", help="Path to save the equity-curve PNG."
    ),
    json_out: bool = typer.Option(
        False, "--json", help="Print the full result as JSON instead of a report."
    ),
):
    """Translate a strategy, backtest it, and print a performance report."""
    result = run_pipeline(
        strategy_text=strategy,
        ticker=ticker,
        start_date=start,
        end_date=end,
        initial_cash=cash,
        chart_path=chart,
    )

    if json_out:
        printable = dict(result)
        # Avoid dumping a huge base64 blob to the terminal.
        if printable.get("chart", {}).get("image_base64"):
            printable["chart"] = {
                k: v for k, v in printable["chart"].items() if k != "image_base64"
            }
        console.print_json(json.dumps(printable))
        raise typer.Exit()

    if not result.get("ok"):
        title = "Clarification needed" if result.get("needs_clarification") else "Request blocked"
        console.print(Panel(result.get("error", "Unknown error"), title=title, border_style="yellow"))
        console.print(f"[dim]{DISCLAIMER}[/dim]")
        raise typer.Exit(code=1)

    _render_report(result, chart)


def _render_report(result: dict, chart_path: Optional[str]) -> None:
    req = result["request"]
    console.print(
        Panel(
            f"[bold]{req['ticker']}[/bold]  {req['start_date']} -> {req['end_date']}\n"
            f"Engine: {result['engine']}    Data source: {result['data_source']}",
            title="StrategyTranslate Backtest",
            border_style="cyan",
        )
    )

    # Rules
    rules = result["strategy_rules"]
    console.print("[bold]Strategy rules[/bold]")
    console.print_json(json.dumps(rules))

    # Metrics
    m = result["metrics"]
    bh = m.get("buy_hold", {})
    table = Table(title="Performance Metrics", show_header=True, header_style="bold magenta")
    table.add_column("Metric")
    table.add_column("Strategy", justify="right")
    table.add_column("Buy & Hold", justify="right")
    table.add_row("Total return %", f"{m['total_return_pct']:.2f}", f"{bh.get('total_return_pct', 0):.2f}")
    table.add_row("Sharpe ratio", f"{m['sharpe_ratio']:.2f}", f"{bh.get('sharpe_ratio', 0):.2f}")
    table.add_row("Max drawdown %", f"{m['max_drawdown_pct']:.2f}", f"{bh.get('max_drawdown_pct', 0):.2f}")
    table.add_row("Win rate %", f"{m['win_rate_pct']:.2f}", "-")
    table.add_row("Trades", str(m["num_trades"]), "-")
    table.add_row("Final equity $", f"{m['final_equity']:.2f}", f"{bh.get('final_equity', 0):.2f}")
    console.print(table)

    # Trade log (first 10)
    trades = result["trade_log"]
    if trades:
        tlog = Table(title=f"Trade Log ({len(trades)} trades, showing up to 10)")
        for col in ("Entry", "Entry $", "Exit", "Exit $", "Return %", "P&L $"):
            tlog.add_column(col, justify="right")
        for t in trades[:10]:
            tlog.add_row(
                t["entry_date"], f"{t['entry_price']:.2f}", t["exit_date"],
                f"{t['exit_price']:.2f}", f"{t['return_pct'] * 100:.2f}", f"{t['pnl']:.2f}",
            )
        console.print(tlog)
    else:
        console.print("[yellow]No completed trades in this period.[/yellow]")

    # Summary
    console.print(Panel(result["summary"], title="Summary", border_style="green"))

    # Chart handling
    if chart_path and result.get("chart", {}).get("path"):
        console.print(f"[dim]Equity curve saved to {result['chart']['path']}[/dim]")
    elif result.get("chart", {}).get("image_base64") and not chart_path:
        # Offer to save the in-memory chart for convenience.
        default_path = f"{req['ticker']}_equity_curve.png"
        with open(default_path, "wb") as fh:
            fh.write(base64.b64decode(result["chart"]["image_base64"]))
        console.print(f"[dim]Equity curve saved to {default_path}[/dim]")

    console.print(f"[dim]{result['disclaimer']}[/dim]")


if __name__ == "__main__":
    app()
