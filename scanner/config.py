"""Configuration loading for scanner strategies."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

DEFAULT_RULES_PATH = Path(__file__).resolve().parent.parent / "rules" / "strategy_rules.json"


@dataclass(frozen=True)
class PremarketScannerConfig:
    """Filter thresholds for the premarket gap scanner."""

    min_gap: float
    min_volume: int
    min_price: float
    max_results: int

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> PremarketScannerConfig:
        return cls(
            min_gap=float(data["min_gap"]),
            min_volume=int(data["min_volume"]),
            min_price=float(data["min_price"]),
            max_results=int(data["max_results"]),
        )


def load_strategy_rules(path: Path | None = None) -> dict[str, Any]:
    """Load the full strategy rules document from JSON."""
    rules_path = path or DEFAULT_RULES_PATH
    with rules_path.open(encoding="utf-8") as rules_file:
        return json.load(rules_file)


def load_premarket_scanner_config(
    path: Path | None = None,
) -> PremarketScannerConfig:
    """Load and validate premarket scanner filters from strategy rules."""
    rules = load_strategy_rules(path)
    scanner_rules = rules.get("premarket_scanner")
    if not isinstance(scanner_rules, dict):
        raise KeyError("Missing or invalid 'premarket_scanner' section in strategy rules")
    return PremarketScannerConfig.from_dict(scanner_rules)
