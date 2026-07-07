"""Human-readable formatting for premarket scanner output."""

from __future__ import annotations

from typing import TYPE_CHECKING

import pandas as pd

if TYPE_CHECKING:
    from scanner.premarket_scanner import PremarketScanResult

MAX_TABLE_ROWS = 15
SEPARATOR_WIDTH = 72

COLUMN_SPECS: tuple[tuple[str, str, str], ...] = (
    ("symbol", "ticker", ">"),
    ("price", "price", ">"),
    ("gap_pct", "gap_pct", ">"),
    ("volume", "volume", ">"),
    ("relative_volume", "relative_volume", ">"),
    ("sma20", "sma20", ">"),
    ("sma50", "sma50", ">"),
)


def _format_summary_section(result: PremarketScanResult) -> list[str]:
    """Build the scan summary header lines."""
    return [
        "=" * SEPARATOR_WIDTH,
        "PREMARKET SCANNER — RESULTADOS",
        "=" * SEPARATOR_WIDTH,
        f"  Tickers analizados        : {result.analyzed_count}",
        f"  Pasaron filtro de gap     : {result.gap_passed_count}",
        f"  Pasaron filtro estrategia : {result.strategy_passed_count}",
        f"  Guardado en               : {result.output_path}",
        "=" * SEPARATOR_WIDTH,
    ]


def _available_columns(df: pd.DataFrame) -> list[tuple[str, str, str]]:
    """Return display columns that exist in the results DataFrame."""
    available: list[tuple[str, str, str]] = []
    for display_name, source_name, align in COLUMN_SPECS:
        if source_name in df.columns:
            available.append((display_name, source_name, align))
    return available


def _format_cell(value: object, column_name: str) -> str:
    """Format a single table cell for display."""
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return "—"

    if column_name == "symbol":
        return str(value)
    if column_name == "price":
        return f"${float(value):.2f}"
    if column_name == "gap_pct":
        gap = float(value)
        sign = "+" if gap >= 0 else ""
        return f"{sign}{gap:.2f}%"
    if column_name == "volume":
        return f"{int(value):,}"
    if column_name in {"relative_volume", "sma20", "sma50"}:
        return f"{float(value):.2f}"

    return str(value)


def _build_display_frame(df: pd.DataFrame, max_rows: int) -> pd.DataFrame:
    """Select and sort the top candidates for tabular display."""
    if df.empty:
        return df.copy()

    sorted_df = df.sort_values("gap_pct", key=abs, ascending=False)
    return sorted_df.head(max_rows).reset_index(drop=True)


def _format_table_tabulate(df: pd.DataFrame, columns: list[tuple[str, str, str]]) -> str:
    """Render the candidates table using tabulate."""
    from tabulate import tabulate

    headers = [display_name for display_name, _, _ in columns]
    rows = [
        [
            _format_cell(row[source_name], display_name)
            for display_name, source_name, _ in columns
        ]
        for _, row in df.iterrows()
    ]
    return tabulate(rows, headers=headers, tablefmt="simple", numalign="right", stralign="left")


def _format_table_manual(df: pd.DataFrame, columns: list[tuple[str, str, str]]) -> str:
    """Render an aligned table without external dependencies."""
    headers = [display_name for display_name, _, _ in columns]
    rows = [
        [
            _format_cell(row[source_name], display_name)
            for display_name, source_name, _ in columns
        ]
        for _, row in df.iterrows()
    ]

    widths = [len(header) for header in headers]
    for row in rows:
        for index, cell in enumerate(row):
            widths[index] = max(widths[index], len(cell))

    def format_row(cells: list[str]) -> str:
        parts: list[str] = []
        for index, (cell, (_, _, align)) in enumerate(zip(cells, columns, strict=True)):
            if align == ">":
                parts.append(cell.rjust(widths[index]))
            else:
                parts.append(cell.ljust(widths[index]))
        return "  ".join(parts)

    header_line = format_row(headers)
    divider = "  ".join("-" * width for width in widths)
    body_lines = [format_row(row) for row in rows]
    return "\n".join([header_line, divider, *body_lines])


def _format_candidates_table(df: pd.DataFrame, max_rows: int = MAX_TABLE_ROWS) -> str:
    """Format the top scanner candidates as an aligned table."""
    display_df = _build_display_frame(df, max_rows)
    columns = _available_columns(display_df)

    if display_df.empty:
        return "  No hay candidatos que cumplan los filtros actuales."
    if not columns:
        return "  No hay columnas disponibles para mostrar."

    try:
        table = _format_table_tabulate(display_df, columns)
    except ImportError:
        table = _format_table_manual(display_df, columns)

    shown = len(display_df)
    total = len(df)
    title = f"Mejores candidatos ({shown} de {total})"
    return f"{title}\n{table}"


def format_scan_results(result: PremarketScanResult, *, max_rows: int = MAX_TABLE_ROWS) -> str:
    """
    Build a formatted string with scan summary and top candidates table.

    Returns a multi-line string suitable for logging or CLI output.
    """
    sections = _format_summary_section(result)
    sections.append("")
    sections.append(_format_candidates_table(result.results, max_rows=max_rows))
    sections.append("=" * SEPARATOR_WIDTH)
    return "\n".join(sections)


def print_scan_summary(result: PremarketScanResult, *, max_rows: int = MAX_TABLE_ROWS) -> None:
    """Print the scan summary and candidates table to stdout."""
    print(format_scan_results(result, max_rows=max_rows))
