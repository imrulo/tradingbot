"""Telegram alert helpers for the trading system."""

from __future__ import annotations

import os
from dataclasses import dataclass
from typing import TYPE_CHECKING

import requests
from dotenv import load_dotenv
from loguru import logger

if TYPE_CHECKING:
    from scanner.premarket_scanner import PremarketScanResult

TELEGRAM_API_URL = "https://api.telegram.org/bot{token}/sendMessage"


@dataclass(frozen=True)
class TelegramConfig:
    bot_token: str
    chat_id: str


def load_telegram_config() -> TelegramConfig | None:
    """Load Telegram credentials from environment variables."""
    load_dotenv()

    bot_token = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
    chat_id = os.getenv("TELEGRAM_CHAT_ID", "").strip()

    if not bot_token or not chat_id:
        logger.warning(
            "Telegram config incomplete: TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID are required"
        )
        return None

    return TelegramConfig(bot_token=bot_token, chat_id=chat_id)


def send_telegram_message(text: str, parse_mode: str = "Markdown") -> bool:
    """Send a message via the Telegram Bot API. Returns True on success."""
    config = load_telegram_config()
    if config is None:
        logger.warning("Skipping Telegram message: configuration not available")
        return False

    url = TELEGRAM_API_URL.format(token=config.bot_token)
    payload = {
        "chat_id": config.chat_id,
        "text": text,
        "parse_mode": parse_mode,
        "disable_web_page_preview": True,
    }

    try:
        response = requests.post(url, json=payload, timeout=15)
        response.raise_for_status()
        return True
    except requests.RequestException as exc:
        logger.error("Failed to send Telegram message: {}", exc)
        return False


def format_premarket_alert(result: PremarketScanResult) -> str:
    """Format a premarket scan result as a Telegram Markdown message."""
    lines = [
        "📈 *Premarket Scanner*",
        "",
        f"🕐 Scan: `{result.scan_time.strftime('%Y-%m-%d %H:%M:%S')}`",
        "",
        "*Resumen*",
        f"• Tickers analizados: {result.tickers_analyzed}",
        f"• Pasaron gap: {result.passed_gap}",
        f"• Pasaron estrategia: {result.passed_strategy}",
        "",
    ]

    if result.candidates:
        lines.append("*Mejores candidatos*")
        for candidate in result.candidates[:8]:
            lines.append(
                f"• *{candidate.symbol}* | gap {candidate.gap_pct:+.1f}% | "
                f"${candidate.price:.2f} | vol rel {candidate.relative_volume:.1f}x"
            )
    else:
        lines.append("_Sin candidatos que cumplan la estrategia._")

    lines.extend(["", f"📁 JSON: `{result.json_path}`"])
    return "\n".join(lines)


def send_premarket_alert(result: PremarketScanResult) -> bool:
    """Format and send a premarket scan alert via Telegram."""
    message = format_premarket_alert(result)
    sent = send_telegram_message(message)

    if sent:
        logger.info("Premarket alert sent to Telegram")
    else:
        logger.warning("Premarket alert could not be sent to Telegram")

    return sent
