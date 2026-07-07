"""Premarket gap scanner with configurable filters and persisted results."""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

import pandas as pd
from loguru import logger

from data.market_data import DEFAULT_TICKERS, fetch_premarket_quotes
from scanner.config import PremarketScannerConfig, load_premarket_scanner_config
from scanner.strategy import apply_basic_strategy_filters, get_strategy_rules


@dataclass(frozen=True)
class PremarketScanResult:
    """Container for scanner output and run metadata."""

    results: pd.DataFrame
    output_path: Path
    analyzed_count: int
    gap_passed_count: int
    strategy_passed_count: int

    @property
    def passed_count(self) -> int:
        """Backward-compatible alias for the final filtered result count."""
        return self.strategy_passed_count

SCANS_DIR = Path(__file__).resolve().parent.parent / "data" / "scans"


def filter_scan_results(
    quotes: pd.DataFrame,
    config: PremarketScannerConfig,
) -> pd.DataFrame:
    """Apply premarket scanner filters and limit to max_results sorted by gap."""
    if quotes.empty:
        return quotes.copy()

    filtered = quotes[
        (quotes["gap_pct"].abs() >= config.min_gap)
        & (quotes["volume"] >= config.min_volume)
        & (quotes["price"] >= config.min_price)
    ].copy()

    filtered = filtered.reindex(
        filtered["gap_pct"].abs().sort_values(ascending=False).index
    )
    return filtered.head(config.max_results).reset_index(drop=True)


def build_scan_filename(timestamp: datetime | None = None) -> str:
    """Build a timestamped scan filename."""
    moment = timestamp or datetime.now()
    return f"premarket_scan_{moment.strftime('%Y-%m-%d_%H%M')}.json"


def save_scan_results(
    results: pd.DataFrame,
    *,
    config: PremarketScannerConfig,
    analyzed_count: int,
    gap_passed_count: int,
    strategy_rules: dict[str, Any],
    output_dir: Path | None = None,
    timestamp: datetime | None = None,
) -> Path:
    """Persist scan output as JSON and return the written file path."""
    scans_dir = output_dir or SCANS_DIR
    scans_dir.mkdir(parents=True, exist_ok=True)

    moment = timestamp or datetime.now()
    output_path = scans_dir / build_scan_filename(moment)

    payload: dict[str, Any] = {
        "scan_type": "premarket_scanner",
        "timestamp": moment.isoformat(timespec="seconds"),
        "filters": {
            "min_gap": config.min_gap,
            "min_volume": config.min_volume,
            "min_price": config.min_price,
            "max_results": config.max_results,
            "strategy_filters": strategy_rules,
        },
        "summary": {
            "analyzed": analyzed_count,
            "gap_passed": gap_passed_count,
            "strategy_passed": len(results),
        },
        "results": results.to_dict(orient="records"),
    }

    with output_path.open("w", encoding="utf-8") as output_file:
        json.dump(payload, output_file, indent=2)

    logger.info("Scan results saved to {}", output_path)
    return output_path


def run_premarket_scan(
    tickers: list[str] | None = None,
    config: PremarketScannerConfig | None = None,
    *,
    output_dir: Path | None = None,
) -> PremarketScanResult:
    """
    Run the premarket scanner end-to-end.

    Returns the filtered DataFrame, saved JSON path, and run counters.
    """
    scanner_config = config or load_premarket_scanner_config()
    symbols = tickers or DEFAULT_TICKERS

    logger.info(
        "Starting premarket scan | tickers={} | min_gap={}% | min_volume={} | min_price=${}",
        len(symbols),
        scanner_config.min_gap,
        scanner_config.min_volume,
        scanner_config.min_price,
    )

    quotes = fetch_premarket_quotes(symbols)
    analyzed_count = len(quotes)
    gap_results = filter_scan_results(quotes, scanner_config)
    gap_passed_count = len(gap_results)

    strategy_rules = get_strategy_rules()
    results = apply_basic_strategy_filters(gap_results, strategy_rules)
    strategy_passed_count = len(results)

    logger.info(
        "Premarket scan complete | analyzed={} | gap_passed={} | strategy_passed={}",
        analyzed_count,
        gap_passed_count,
        strategy_passed_count,
    )

    output_path = save_scan_results(
        results,
        config=scanner_config,
        analyzed_count=analyzed_count,
        gap_passed_count=gap_passed_count,
        strategy_rules=strategy_rules,
        output_dir=output_dir,
    )
    return PremarketScanResult(
        results=results,
        output_path=output_path,
        analyzed_count=analyzed_count,
        gap_passed_count=gap_passed_count,
        strategy_passed_count=strategy_passed_count,
    )


def _print_scan_summary(
    results: pd.DataFrame,
    analyzed_count: int,
    gap_passed_count: int,
    strategy_passed_count: int,
    output_path: Path,
) -> None:
    """Render a concise CLI summary for manual runs."""
    separator = "=" * 60

    print(separator)
    print("PREMARKET SCANNER SUMMARY")
    print(separator)
    print(f"Tickers analyzed      : {analyzed_count}")
    print(f"Passed gap filters    : {gap_passed_count}")
    print(f"Passed strategy filters: {strategy_passed_count}")
    print(f"Saved to              : {output_path}")
    print(separator)

    if results.empty:
        print("No tickers matched the current filters.")
        return

    top_by_gap = results.sort_values("gap_pct", key=abs, ascending=False).head(5)
    print("Top 5 by gap:")
    for _, row in top_by_gap.iterrows():
        direction = "+" if row["gap_pct"] >= 0 else ""
        print(
            f"  {row['ticker']:<6} gap={direction}{row['gap_pct']:.2f}%  "
            f"price=${row['price']:.2f}  volume={int(row['volume']):,}"
        )
    print(separator)


if __name__ == "__main__":
    scanner_config = load_premarket_scanner_config()
    scan_run = run_premarket_scan(config=scanner_config)
    _print_scan_summary(
        scan_run.results,
        scan_run.analyzed_count,
        scan_run.gap_passed_count,
        scan_run.strategy_passed_count,
        scan_run.output_path,
    )
