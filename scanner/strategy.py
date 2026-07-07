"""Configurable strategy filters applied on top of scanner results."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

import pandas as pd
import pandas_ta as ta
import yfinance as yf
from loguru import logger

from scanner.config import load_strategy_rules

DEFAULT_STRATEGY_FILTERS: dict[str, Any] = {
    "require_above_sma20": False,
    "require_above_sma50": False,
    "min_relative_volume": 0.0,
}

HISTORY_PERIOD = "6mo"
SMA20_LENGTH = 20
SMA50_LENGTH = 50
RELATIVE_VOLUME_LOOKBACK = 20

FilterMask = Callable[[pd.DataFrame, dict[str, Any]], pd.Series]


def get_strategy_rules(path: Path | None = None) -> dict[str, Any]:
    """Load and merge strategy filter rules from ``strategy_rules.json``."""
    rules = load_strategy_rules(path)
    strategy_filters = rules.get("strategy_filters")
    if not isinstance(strategy_filters, dict):
        raise KeyError("Missing or invalid 'strategy_filters' section in strategy rules")

    merged = {**DEFAULT_STRATEGY_FILTERS, **strategy_filters}
    merged["min_relative_volume"] = float(merged["min_relative_volume"])
    merged["require_above_sma20"] = bool(merged["require_above_sma20"])
    merged["require_above_sma50"] = bool(merged["require_above_sma50"])
    return merged


def _active_indicator_columns(rules: dict[str, Any]) -> set[str]:
    """Return indicator columns required by the enabled strategy rules."""
    needed: set[str] = set()
    if rules.get("require_above_sma20"):
        needed.add("sma20")
    if rules.get("require_above_sma50"):
        needed.add("sma50")
    if float(rules.get("min_relative_volume", 0.0)) > 0:
        needed.add("relative_volume")
    return needed


def _fetch_daily_history(ticker: str) -> pd.DataFrame | None:
    """Download recent daily OHLCV history for a single ticker."""
    try:
        history = yf.Ticker(ticker).history(period=HISTORY_PERIOD, auto_adjust=True)
    except Exception as exc:
        logger.warning("Failed to download history for {}: {}", ticker, exc)
        return None

    if history.empty:
        logger.debug("No historical data returned for {}", ticker)
        return None
    return history


def _compute_indicators(
    ticker: str,
    current_price: float,
    current_volume: int,
) -> dict[str, float | None]:
    """Compute SMA and relative volume indicators for one ticker."""
    history = _fetch_daily_history(ticker)
    if history is None:
        return {"sma20": None, "sma50": None, "relative_volume": None}

    close = history["Close"]
    volume = history["Volume"]

    sma20_value: float | None = None
    sma50_value: float | None = None
    relative_volume: float | None = None

    if len(close) >= SMA20_LENGTH:
        sma20_series = ta.sma(close, length=SMA20_LENGTH)
        if sma20_series is not None and not sma20_series.empty:
            sma20_value = float(sma20_series.iloc[-1])

    if len(close) >= SMA50_LENGTH:
        sma50_series = ta.sma(close, length=SMA50_LENGTH)
        if sma50_series is not None and not sma50_series.empty:
            sma50_value = float(sma50_series.iloc[-1])

    if len(volume) >= RELATIVE_VOLUME_LOOKBACK:
        average_volume = float(volume.tail(RELATIVE_VOLUME_LOOKBACK).mean())
        if average_volume > 0:
            relative_volume = round(current_volume / average_volume, 2)

    logger.debug(
        "Indicators for {} | price={:.2f} | sma20={} | sma50={} | rel_vol={}",
        ticker,
        current_price,
        sma20_value,
        sma50_value,
        relative_volume,
    )
    return {
        "sma20": sma20_value,
        "sma50": sma50_value,
        "relative_volume": relative_volume,
    }


def _enrich_with_technical_indicators(
    df: pd.DataFrame,
    columns: set[str],
) -> pd.DataFrame:
    """Add missing technical indicator columns to the scanner DataFrame."""
    if df.empty or not columns:
        return df.copy()

    enriched = df.copy()
    for column in columns:
        if column not in enriched.columns:
            enriched[column] = pd.NA

    for index, row in enriched.iterrows():
        ticker = str(row["ticker"])
        missing = {column for column in columns if pd.isna(enriched.at[index, column])}
        if not missing:
            continue

        indicators = _compute_indicators(
            ticker=ticker,
            current_price=float(row["price"]),
            current_volume=int(row["volume"]),
        )
        for column in missing:
            enriched.at[index, column] = indicators.get(column)

    return enriched


def _mask_above_sma20(df: pd.DataFrame, rules: dict[str, Any]) -> pd.Series:
    if not rules.get("require_above_sma20"):
        return pd.Series(True, index=df.index)
    return (df["price"] > df["sma20"]) & df["sma20"].notna()


def _mask_above_sma50(df: pd.DataFrame, rules: dict[str, Any]) -> pd.Series:
    if not rules.get("require_above_sma50"):
        return pd.Series(True, index=df.index)
    return (df["price"] > df["sma50"]) & df["sma50"].notna()


def _mask_min_relative_volume(df: pd.DataFrame, rules: dict[str, Any]) -> pd.Series:
    minimum = float(rules.get("min_relative_volume", 0.0))
    if minimum <= 0:
        return pd.Series(True, index=df.index)
    return (df["relative_volume"] >= minimum) & df["relative_volume"].notna()


STRATEGY_FILTER_MASKS: tuple[FilterMask, ...] = (
    _mask_above_sma20,
    _mask_above_sma50,
    _mask_min_relative_volume,
)


def apply_basic_strategy_filters(
    df: pd.DataFrame,
    rules: dict[str, Any],
) -> pd.DataFrame:
    """
    Apply configurable technical strategy filters to scanner results.

    Supported ``rules`` keys:
    - ``require_above_sma20``: keep rows with price above SMA20
    - ``require_above_sma50``: keep rows with price above SMA50
    - ``min_relative_volume``: minimum relative volume threshold
    """
    if df.empty:
        return df.copy()

    needed_columns = _active_indicator_columns(rules)
    missing_columns = needed_columns - set(df.columns)
    working = df.copy()

    if missing_columns:
        logger.info(
            "Enriching {} tickers with indicators: {}",
            len(working),
            ", ".join(sorted(missing_columns)),
        )
        working = _enrich_with_technical_indicators(working, needed_columns)

    combined_mask = pd.Series(True, index=working.index)
    for mask_fn in STRATEGY_FILTER_MASKS:
        combined_mask &= mask_fn(working, rules)

    filtered = working[combined_mask].reset_index(drop=True)
    logger.info(
        "Strategy filters applied | input={} | passed={}",
        len(df),
        len(filtered),
    )
    return filtered
