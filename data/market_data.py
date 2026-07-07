"""Market data fetching with retries and structured logging."""

from __future__ import annotations

import time
from typing import Any

import pandas as pd
import yfinance as yf
from loguru import logger

DEFAULT_TICKERS: list[str] = [
    "AAPL",
    "MSFT",
    "NVDA",
    "TSLA",
    "AMD",
    "META",
    "AMZN",
    "GOOGL",
    "NFLX",
    "INTC",
    "PLTR",
    "SOFI",
    "RIVN",
    "LCID",
    "NIO",
    "COIN",
    "MARA",
    "RIOT",
    "GME",
    "AMC",
]

MAX_RETRIES = 3
RETRY_DELAY_SECONDS = 1.5


def _extract_quote(ticker: str) -> dict[str, Any] | None:
    """Fetch a single ticker's premarket quote fields."""
    stock = yf.Ticker(ticker)
    info = stock.fast_info

    price = getattr(info, "last_price", None) or getattr(info, "regular_market_price", None)
    previous_close = getattr(info, "previous_close", None)
    volume = getattr(info, "last_volume", None) or getattr(info, "regular_market_volume", None)

    if price is None or previous_close is None or previous_close <= 0:
        logger.debug("Skipping {}: incomplete quote data", ticker)
        return None

    gap_pct = ((price - previous_close) / previous_close) * 100.0
    return {
        "ticker": ticker.upper(),
        "price": float(price),
        "previous_close": float(previous_close),
        "volume": int(volume or 0),
        "gap_pct": round(gap_pct, 2),
    }


def fetch_premarket_quotes(
    tickers: list[str] | None = None,
    *,
    max_retries: int = MAX_RETRIES,
    retry_delay_seconds: float = RETRY_DELAY_SECONDS,
) -> pd.DataFrame:
    """
    Fetch premarket-style quotes for the given tickers.

    Retries transient failures per ticker and returns a DataFrame with one row
    per successfully analyzed symbol.
    """
    symbols = tickers or DEFAULT_TICKERS
    rows: list[dict[str, Any]] = []

    logger.info("Fetching premarket quotes for {} tickers", len(symbols))

    for symbol in symbols:
        quote: dict[str, Any] | None = None
        for attempt in range(1, max_retries + 1):
            try:
                quote = _extract_quote(symbol)
                break
            except Exception as exc:
                if attempt == max_retries:
                    logger.warning(
                        "Failed to fetch {} after {} attempts: {}",
                        symbol,
                        max_retries,
                        exc,
                    )
                else:
                    logger.debug(
                        "Retry {}/{} for {} after error: {}",
                        attempt,
                        max_retries,
                        symbol,
                        exc,
                    )
                    time.sleep(retry_delay_seconds)

        if quote is not None:
            rows.append(quote)

    if not rows:
        logger.warning("No tickers returned valid quote data")
        return pd.DataFrame(
            columns=["ticker", "price", "previous_close", "volume", "gap_pct"]
        )

    frame = pd.DataFrame(rows)
    logger.info("Successfully analyzed {} of {} tickers", len(frame), len(symbols))
    return frame
