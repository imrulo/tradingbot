"""Market data download and screening utilities using yfinance."""

from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Any

import pandas as pd
import requests
import yfinance as yf
from loguru import logger

DEFAULT_GAINER_FILTERS: dict[str, float | int] = {
    "min_gap": 5.0,
    "min_volume": 50_000,
    "min_price": 3.0,
}

SCREENER_URL = (
    "https://query1.finance.yahoo.com/v1/finance/screener/predefined/saved"
)
SCREENER_IDS = ("day_gainers", "most_actives")
RESULT_COLUMNS = (
    "symbol",
    "price",
    "previous_close",
    "gap_pct",
    "volume",
    "market_cap",
    "change_pct",
)


@dataclass(frozen=True)
class GainerFilters:
    """Filter thresholds for the premarket gainers scanner."""

    min_gap: float = 5.0
    min_volume: int = 50_000
    min_price: float = 3.0

    @classmethod
    def from_mapping(
        cls,
        filters: dict[str, Any] | None = None,
        **overrides: Any,
    ) -> GainerFilters:
        """Build filters from a dict (e.g. rules.json) with optional overrides."""
        merged: dict[str, Any] = {**DEFAULT_GAINER_FILTERS}
        if filters:
            merged.update(filters)
        merged.update(overrides)
        return cls(
            min_gap=float(merged["min_gap"]),
            min_volume=int(merged["min_volume"]),
            min_price=float(merged["min_price"]),
        )


class MarketData:
    """Robust market data access with retries and per-ticker error isolation."""

    def __init__(self, max_retries: int = 3, retry_delay: float = 1.0) -> None:
        self.max_retries = max_retries
        self.retry_delay = retry_delay
        self._session = requests.Session()
        self._session.headers.update(
            {
                "User-Agent": (
                    "Mozilla/5.0 (compatible; TradingBot/1.0; +https://github.com)"
                ),
            }
        )

    def download(
        self,
        symbol: str,
        period: str = "5d",
        interval: str = "1d",
        **kwargs: Any,
    ) -> pd.DataFrame:
        """Download OHLCV history for a single ticker."""
        logger.info("Downloading market data for {}", symbol)
        last_error: Exception | None = None

        for attempt in range(1, self.max_retries + 1):
            try:
                frame = yf.download(
                    symbol,
                    period=period,
                    interval=interval,
                    progress=False,
                    auto_adjust=False,
                    **kwargs,
                )
                if frame.empty:
                    raise ValueError(f"No data returned for {symbol}")
                logger.info(
                    "Downloaded {} rows for {} (attempt {}/{})",
                    len(frame),
                    symbol,
                    attempt,
                    self.max_retries,
                )
                return frame
            except Exception as exc:
                last_error = exc
                logger.warning(
                    "Download failed for {} on attempt {}/{}: {}",
                    symbol,
                    attempt,
                    self.max_retries,
                    exc,
                )
                if attempt < self.max_retries:
                    time.sleep(self.retry_delay)

        raise RuntimeError(
            f"Failed to download {symbol} after {self.max_retries} attempts"
        ) from last_error

    def download_many(
        self,
        symbols: list[str],
        period: str = "5d",
        interval: str = "1d",
        **kwargs: Any,
    ) -> dict[str, pd.DataFrame]:
        """Download multiple tickers; failed symbols are skipped."""
        results: dict[str, pd.DataFrame] = {}

        for symbol in symbols:
            try:
                results[symbol] = self.download(
                    symbol,
                    period=period,
                    interval=interval,
                    **kwargs,
                )
            except Exception as exc:
                logger.warning("Skipping {} after repeated failures: {}", symbol, exc)

        logger.info(
            "Batch download finished: {}/{} symbols succeeded",
            len(results),
            len(symbols),
        )
        return results

    def fetch_screener_symbols(
        self,
        screener_ids: tuple[str, ...] = SCREENER_IDS,
        count: int = 100,
    ) -> list[str]:
        """Fetch candidate symbols from Yahoo Finance predefined screeners."""
        symbols: list[str] = []
        seen: set[str] = set()

        for screener_id in screener_ids:
            try:
                batch = self._fetch_screener_batch(screener_id, count=count)
            except Exception as exc:
                logger.warning(
                    "Screener '{}' unavailable, trying next source: {}",
                    screener_id,
                    exc,
                )
                continue

            for symbol in batch:
                if symbol not in seen:
                    seen.add(symbol)
                    symbols.append(symbol)

            if symbols:
                logger.info(
                    "Loaded {} symbols from screener '{}'",
                    len(symbols),
                    screener_id,
                )
                break

        if not symbols:
            logger.warning("Screeners failed; using fallback symbol universe")
            symbols = self._fallback_universe()

        return symbols

    def get_premarket_gainers(
        self,
        filters: dict[str, Any] | None = None,
        min_gap: float | None = None,
        min_volume: int | None = None,
        min_price: float | None = None,
        count: int = 100,
    ) -> pd.DataFrame:
        """Scan for premarket/day gainers matching gap, volume, and price filters."""
        resolved = GainerFilters.from_mapping(
            filters,
            **{
                key: value
                for key, value in {
                    "min_gap": min_gap,
                    "min_volume": min_volume,
                    "min_price": min_price,
                }.items()
                if value is not None
            },
        )

        logger.info(
            "Scanning premarket gainers (gap>={}%, volume>={}, price>=${})",
            resolved.min_gap,
            resolved.min_volume,
            resolved.min_price,
        )

        symbols = self.fetch_screener_symbols(count=count)
        rows: list[dict[str, Any]] = []

        for symbol in symbols:
            row = self._build_gainer_row(symbol)
            if row is None:
                continue
            if self._passes_filters(row, resolved):
                rows.append(row)

        if not rows:
            logger.info("No symbols matched the premarket gainer filters")
            return pd.DataFrame(columns=list(RESULT_COLUMNS))

        frame = pd.DataFrame(rows)
        frame = frame.sort_values("gap_pct", ascending=False).reset_index(drop=True)
        frame = frame.loc[:, list(RESULT_COLUMNS)]

        logger.info("Premarket scan complete: {} matches", len(frame))
        return frame

    def _fetch_screener_batch(self, screener_id: str, count: int) -> list[str]:
        params = {"scrIds": screener_id, "count": count}
        last_error: Exception | None = None

        for attempt in range(1, self.max_retries + 1):
            try:
                response = self._session.get(
                    SCREENER_URL,
                    params=params,
                    timeout=15,
                )
                response.raise_for_status()
                payload = response.json()
                quotes = (
                    payload.get("finance", {})
                    .get("result", [{}])[0]
                    .get("quotes", [])
                )
                symbols = [
                    str(quote.get("symbol", "")).strip().upper()
                    for quote in quotes
                    if quote.get("symbol")
                ]
                if not symbols:
                    raise ValueError(f"Screener '{screener_id}' returned no symbols")
                return symbols
            except Exception as exc:
                last_error = exc
                logger.warning(
                    "Screener '{}' failed on attempt {}/{}: {}",
                    screener_id,
                    attempt,
                    self.max_retries,
                    exc,
                )
                if attempt < self.max_retries:
                    time.sleep(self.retry_delay)

        raise RuntimeError(
            f"Screener '{screener_id}' failed after {self.max_retries} attempts"
        ) from last_error

    def _build_gainer_row(self, symbol: str) -> dict[str, Any] | None:
        last_error: Exception | None = None

        for attempt in range(1, self.max_retries + 1):
            try:
                ticker = yf.Ticker(symbol)
                info = ticker.info or {}
                fast_info = getattr(ticker, "fast_info", {}) or {}

                previous_close = self._pick_number(
                    info,
                    fast_info,
                    "regularMarketPreviousClose",
                    "previous_close",
                )
                price = self._pick_number(
                    info,
                    fast_info,
                    "preMarketPrice",
                    "regularMarketPrice",
                    "last_price",
                    "lastPrice",
                )
                volume = int(
                    self._pick_number(
                        info,
                        fast_info,
                        "preMarketVolume",
                        "regularMarketVolume",
                        "last_volume",
                        "volume",
                        default=0,
                    )
                )
                change_pct = self._pick_number(
                    info,
                    fast_info,
                    "preMarketChangePercent",
                    "regularMarketChangePercent",
                    default=0.0,
                )
                market_cap = self._pick_number(
                    info,
                    fast_info,
                    "marketCap",
                    default=0.0,
                )

                if previous_close is None or previous_close <= 0 or price is None:
                    logger.warning("Incomplete quote data for {}", symbol)
                    return None

                gap_pct = ((price - previous_close) / previous_close) * 100.0

                return {
                    "symbol": symbol,
                    "price": round(float(price), 4),
                    "previous_close": round(float(previous_close), 4),
                    "gap_pct": round(float(gap_pct), 2),
                    "volume": volume,
                    "market_cap": float(market_cap or 0.0),
                    "change_pct": round(float(change_pct), 2),
                }
            except Exception as exc:
                last_error = exc
                logger.warning(
                    "Quote lookup failed for {} on attempt {}/{}: {}",
                    symbol,
                    attempt,
                    self.max_retries,
                    exc,
                )
                if attempt < self.max_retries:
                    time.sleep(self.retry_delay)

        logger.warning(
            "Skipping {} after {} failed quote attempts: {}",
            symbol,
            self.max_retries,
            last_error,
        )
        return None

    @staticmethod
    def _pick_number(
        info: dict[str, Any],
        fast_info: dict[str, Any] | Any,
        *keys: str,
        default: float | None = None,
    ) -> float | None:
        for key in keys:
            if key in info and info[key] is not None:
                return float(info[key])
            if isinstance(fast_info, dict) and key in fast_info:
                if fast_info[key] is not None:
                    return float(fast_info[key])
            if hasattr(fast_info, key):
                value = getattr(fast_info, key)
                if value is not None:
                    return float(value)
        return default

    @staticmethod
    def _passes_filters(row: dict[str, Any], filters: GainerFilters) -> bool:
        return (
            row["gap_pct"] >= filters.min_gap
            and row["volume"] >= filters.min_volume
            and row["price"] >= filters.min_price
        )

    @staticmethod
    def _fallback_universe() -> list[str]:
        """Simple liquid universe used when Yahoo screeners are unavailable."""
        return [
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
            "SOFI",
            "RIVN",
            "LCID",
            "MARA",
            "COIN",
            "GME",
            "AMC",
            "NIO",
            "INTC",
            "BAC",
        ]


def get_premarket_gainers(
    min_gap: float = 5.0,
    min_volume: int = 50_000,
    min_price: float = 3.0,
    filters: dict[str, Any] | None = None,
    count: int = 100,
) -> pd.DataFrame:
    """Convenience wrapper around :meth:`MarketData.get_premarket_gainers`."""
    client = MarketData()
    return client.get_premarket_gainers(
        filters=filters,
        min_gap=min_gap,
        min_volume=min_volume,
        min_price=min_price,
        count=count,
    )


if __name__ == "__main__":
    logger.info("Starting premarket gainers scanner demo")

    demo_filters = {
        "min_gap": 5.0,
        "min_volume": 50_000,
        "min_price": 3.0,
    }

    results = get_premarket_gainers(filters=demo_filters)

    if results.empty:
        logger.info("Demo scan finished with no matches")
        print("\nNo premarket gainers matched the current filters.\n")
    else:
        logger.info("Demo scan finished with {} matches", len(results))
        print("\nPremarket gainers:\n")
        print(results.to_string(index=False))
        print()
