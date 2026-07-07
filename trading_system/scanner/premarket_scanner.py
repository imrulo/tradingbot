"""Premarket gap scanner for detecting early-session trading candidates."""

from __future__ import annotations

import argparse
import json
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path

import yfinance as yf
from loguru import logger

from alerts.telegram import send_premarket_alert

DEFAULT_WATCHLIST = [
    "AAPL",
    "MSFT",
    "NVDA",
    "TSLA",
    "AMD",
    "META",
    "AMZN",
    "GOOGL",
    "NFLX",
    "PLTR",
]

MIN_GAP_PCT = 2.0
MIN_RELATIVE_VOLUME = 1.5
OUTPUT_DIR = Path("data/scans")


@dataclass(frozen=True)
class PremarketCandidate:
    symbol: str
    gap_pct: float
    price: float
    relative_volume: float


@dataclass(frozen=True)
class PremarketScanResult:
    scan_time: datetime
    tickers_analyzed: int
    passed_gap: int
    passed_strategy: int
    candidates: list[PremarketCandidate]
    json_path: str


def _compute_gap_pct(previous_close: float, current_price: float) -> float:
    if previous_close <= 0:
        return 0.0
    return ((current_price - previous_close) / previous_close) * 100


def _passes_strategy(gap_pct: float, relative_volume: float) -> bool:
    return gap_pct >= MIN_GAP_PCT and relative_volume >= MIN_RELATIVE_VOLUME


def _fetch_ticker_metrics(symbol: str) -> PremarketCandidate | None:
    try:
        ticker = yf.Ticker(symbol)
        info = ticker.fast_info
        previous_close = float(getattr(info, "previous_close", 0) or 0)
        current_price = float(
            getattr(info, "last_price", 0) or getattr(info, "regular_market_price", 0) or 0
        )

        if previous_close <= 0 or current_price <= 0:
            logger.debug("Skipping {}: missing price data", symbol)
            return None

        gap_pct = _compute_gap_pct(previous_close, current_price)

        history = ticker.history(period="1mo", interval="1d", auto_adjust=True)
        relative_volume = 1.0
        if history is not None and not history.empty and "Volume" in history.columns:
            avg_volume = float(history["Volume"].tail(20).mean())
            last_volume = float(history["Volume"].iloc[-1])
            if avg_volume > 0:
                relative_volume = last_volume / avg_volume

        return PremarketCandidate(
            symbol=symbol,
            gap_pct=gap_pct,
            price=current_price,
            relative_volume=relative_volume,
        )
    except Exception as exc:
        logger.warning("Failed to analyze {}: {}", symbol, exc)
        return None


def _save_scan_result(result: PremarketScanResult) -> None:
    output_path = Path(result.json_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    payload = {
        "scan_time": result.scan_time.isoformat(),
        "tickers_analyzed": result.tickers_analyzed,
        "passed_gap": result.passed_gap,
        "passed_strategy": result.passed_strategy,
        "candidates": [asdict(candidate) for candidate in result.candidates],
        "json_path": result.json_path,
    }
    output_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")


def print_scan_summary(result: PremarketScanResult) -> None:
    """Print a human-readable summary of the scan to stdout."""
    print(f"\nPremarket scan @ {result.scan_time.strftime('%Y-%m-%d %H:%M:%S')}")
    print(f"Tickers analyzed: {result.tickers_analyzed}")
    print(f"Passed gap filter: {result.passed_gap}")
    print(f"Passed strategy: {result.passed_strategy}")

    if result.candidates:
        print("\nTop candidates:")
        for candidate in result.candidates[:8]:
            print(
                f"  {candidate.symbol:6} | gap {candidate.gap_pct:+6.1f}% | "
                f"${candidate.price:8.2f} | vol rel {candidate.relative_volume:4.1f}x"
            )
    else:
        print("\nNo candidates matched the strategy.")

    print(f"\nSaved results to: {result.json_path}")


def run_premarket_scan(
    symbols: list[str] | None = None,
    send_alert: bool = False,
) -> PremarketScanResult:
    """Run the premarket scanner and optionally send a Telegram alert."""
    watchlist = symbols or DEFAULT_WATCHLIST
    scan_time = datetime.now()
    logger.info("Starting premarket scan for {} tickers", len(watchlist))

    analyzed: list[PremarketCandidate] = []
    for symbol in watchlist:
        metrics = _fetch_ticker_metrics(symbol)
        if metrics is not None:
            analyzed.append(metrics)

    passed_gap = [candidate for candidate in analyzed if candidate.gap_pct >= MIN_GAP_PCT]
    passed_strategy = [candidate for candidate in passed_gap if _passes_strategy(
        candidate.gap_pct, candidate.relative_volume
    )]
    passed_strategy.sort(key=lambda item: (item.gap_pct, item.relative_volume), reverse=True)

    timestamp = scan_time.strftime("%Y%m%d_%H%M%S")
    json_path = str(OUTPUT_DIR / f"premarket_scan_{timestamp}.json")

    result = PremarketScanResult(
        scan_time=scan_time,
        tickers_analyzed=len(watchlist),
        passed_gap=len(passed_gap),
        passed_strategy=len(passed_strategy),
        candidates=passed_strategy,
        json_path=json_path,
    )

    _save_scan_result(result)
    print_scan_summary(result)

    if send_alert:
        try:
            send_premarket_alert(result)
        except Exception as exc:
            logger.error("Telegram alert failed unexpectedly: {}", exc)

    return result


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Run the premarket gap scanner.")
    parser.add_argument(
        "--alert",
        action="store_true",
        help="Send scan results to Telegram after completion.",
    )
    return parser.parse_args()


if __name__ == "__main__":
    args = _parse_args()
    run_premarket_scan(send_alert=args.alert)
