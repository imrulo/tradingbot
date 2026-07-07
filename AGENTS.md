# AGENTS.md

## Cursor Cloud specific instructions

### Project layout
- The Python project lives in the `trading_system/` subdirectory (not the repo root). Run all Python commands from there.

### Environment
- Python 3.12 is used. The virtual environment lives at `trading_system/.venv`.
- Creating a venv requires the `python3.12-venv` system package (installed via apt); the base image does not ship it by default.
- Activate the environment before running anything: `source trading_system/.venv/bin/activate`.
- Installed versions resolve to numpy 2.x, pandas 3.x and `pandas_ta` 0.4.x (the modern `0.4.x` line, which is numpy-2 compatible — do not downgrade to the old `0.3.14b0` release, which breaks on numpy 2).

### Running / verifying
- Entry point is `trading_system/main.py` (currently a stub): `python main.py`.
- `yfinance` needs outbound network access to download market data; it works in this environment.
