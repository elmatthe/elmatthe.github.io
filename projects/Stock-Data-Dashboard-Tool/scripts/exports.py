"""Export helpers for analysis outputs."""

from __future__ import annotations

from pathlib import Path

import pandas as pd
from openpyxl.drawing.image import Image as ExcelImage
from PIL import Image


import re

_FORMULA = re.compile(r"^[=+\-@\t\r\n\uFF1D\uFF0B\uFF0D\uFF20]")
# Where a cell of its own can start inside a text of a CSV file, depending on how it is opened:
# after ";" (the list separator in much of Europe), a tab or a line break, and after a comma too,
# because Excel's text import ends the row at a line break inside quotes and reads on without
# them. Quotes in between do not stop it.
_INNER_FORMULA = re.compile(r'(?<=[,;\t\r\n])(?="*[=+\-@\uFF1D\uFF0B\uFF0D\uFF20])')


def safe_text(value: object) -> object:
    """Text a spreadsheet would read as a formula is written as text (D5)."""
    if isinstance(value, str) and _FORMULA.match(value):
        return "'" + value
    return value


def safe_csv_text(value: object) -> object:
    """safe_text for a CSV file, where the reader chooses the separator: also marked wherever a
    separator or a line break inside the text could start a formula. Other text is unchanged."""
    return safe_text(_INNER_FORMULA.sub("'", value)) if isinstance(value, str) else value


def _safe_frame(frame: pd.DataFrame | None, safe=safe_text) -> pd.DataFrame:
    """The table with every text cell, row label and header passed through `safe`. Decided
    by the cell, not by the column's dtype (pandas 3 gives text columns "str", not "object").
    Numbers and dates are the same values as before."""
    if frame is None:
        return pd.DataFrame()
    columns = {i: [safe(v) for v in frame.iloc[:, i]] if _may_hold_text(frame.dtypes.iloc[i]) else frame.iloc[:, i].array for i in range(frame.shape[1])}
    index = frame.index if not _may_hold_text(frame.index.dtype) else pd.Index([safe(v) for v in frame.index], name=safe(frame.index.name))
    out = pd.DataFrame(columns, index=index)
    out.columns = [safe(str(c)) for c in frame.columns]
    return out


def _may_hold_text(dtype: object) -> bool:
    return not (pd.api.types.is_numeric_dtype(dtype) or pd.api.types.is_datetime64_any_dtype(dtype))


def _write_csv(frame: pd.DataFrame | None, path: Path, **options) -> None:
    _safe_frame(frame, safe_csv_text).to_csv(path, **options)


def _settings_frame(settings: dict | None) -> pd.DataFrame:
    rows = []
    for key, value in (settings or {}).items():
        if key == "tickers":
            value = ", ".join(t["ticker"] for t in value)
        if key == "risk_free_rate":
            value = f"{value * 100:g}% per year"
        rows.append({"Setting": key, "Value": safe_text(str(value))})
    rows.append({"Setting": "data", "Value": "Prices and Returns sheets hold the exact inputs of every figure; metrics can be recomputed from them."})
    rows.append({"Setting": "pairing", "Value": "Correlation, beta and regression use only returns over identical intervals (the same previous and current "
                 "date; the same ISO weeks or months for weekly or monthly prices). Returns on one Returns row can span different "
                 "intervals when the markets' holidays differ."})
    return pd.DataFrame(rows)


PLOT_EXPORT_FILENAMES = {
    "Indexed Price": "indexed_price_chart",
    "Cumulative Return": "cumulative_return_chart",
    "Correlation Heatmap": "correlation_heatmap",
    "Risk / Return Scatter": "risk_return_scatter",
    "Drawdown Chart": "drawdown_chart",
    "Rolling Volatility": "rolling_volatility",
    "Rolling Correlation": "rolling_correlation_vs_benchmark",
    "Regression Scatter": "regression_scatter",
}


def export_results_to_excel(
    output_path: str,
    metrics: pd.DataFrame,
    corr_matrix: pd.DataFrame,
    regression_results: pd.DataFrame,
    warnings: list[str],
    plot_paths: dict[str, str] | None = None,
    prices: pd.DataFrame | None = None,
    returns: pd.DataFrame | None = None,
    settings: dict | None = None,
) -> str:
    path = Path(output_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    export_warnings = [safe_text(w) for w in warnings]
    with pd.ExcelWriter(path, engine="openpyxl") as writer:
        _safe_frame(metrics).to_excel(writer, sheet_name="Dashboard Metrics", index=False)
        _safe_frame(corr_matrix).to_excel(writer, sheet_name="Correlation Matrix")
        _safe_frame(regression_results).to_excel(writer, sheet_name="Regression Results", index=False)
        if prices is not None:
            _safe_frame(prices).to_excel(writer, sheet_name="Prices", index_label="Date")
        if returns is not None:
            _safe_frame(returns).to_excel(writer, sheet_name="Returns", index_label="Date")
        _settings_frame(settings).to_excel(writer, sheet_name="Settings", index=False)
        workbook = writer.book
        charts_sheet = workbook.create_sheet("Charts")
        row = 1
        for chart_name, chart_path in (plot_paths or {}).items():
            charts_sheet.cell(row=row, column=1, value=chart_name)
            image_path = Path(chart_path)
            if not image_path.exists():
                note = f"Chart skipped because file was missing: {chart_name} ({image_path})"
                charts_sheet.cell(row=row + 1, column=1, value=note)
                export_warnings.append(note)
                row += 4
                continue
            try:
                image = ExcelImage(str(image_path))
                image.width = 640
                image.height = 390
                charts_sheet.add_image(image, f"A{row + 1}")
                row += 24
            except Exception as exc:
                note = f"Chart skipped because Excel image insertion failed: {chart_name} ({exc})"
                charts_sheet.cell(row=row + 1, column=1, value=note)
                export_warnings.append(note)
                row += 4
        pd.DataFrame({"Warning": export_warnings}).to_excel(writer, sheet_name="Warnings", index=False)
    return str(path)


def export_results_to_csv_folder(
    output_folder: str,
    metrics: pd.DataFrame,
    corr_matrix: pd.DataFrame,
    regression_results: pd.DataFrame,
    warnings: list[str],
    prices: pd.DataFrame | None = None,
    returns: pd.DataFrame | None = None,
    settings: dict | None = None,
) -> str:
    folder = Path(output_folder)
    folder.mkdir(parents=True, exist_ok=True)
    _write_csv(metrics, folder / "dashboard_metrics.csv", index=False)
    _write_csv(corr_matrix, folder / "correlation_matrix.csv")
    _write_csv(regression_results, folder / "regression_results.csv", index=False)
    _write_csv(pd.DataFrame({"Warning": warnings}), folder / "warnings.csv", index=False)
    if prices is not None:
        _write_csv(prices, folder / "prices.csv", index_label="Date")
    if returns is not None:
        _write_csv(returns, folder / "returns.csv", index_label="Date")
    _write_csv(_settings_frame(settings), folder / "settings.csv", index=False)
    return str(folder)


def export_plot_images(
    output_folder: str | Path,
    plot_paths: dict[str, str],
    timestamp: str,
    export_jpg: bool = True,
    export_png: bool = False,
) -> Path:
    folder = Path(output_folder) / f"stock_analysis_images_{timestamp}"
    folder.mkdir(parents=True, exist_ok=True)
    notes = []
    for chart_name, chart_path in (plot_paths or {}).items():
        source = Path(chart_path)
        base_name = PLOT_EXPORT_FILENAMES.get(chart_name, chart_name.lower().replace(" ", "_").replace("/", "_"))
        if not source.exists():
            notes.append(f"Skipped missing image: {chart_name} ({source})")
            continue
        if export_png:
            try:
                (folder / f"{base_name}.png").write_bytes(source.read_bytes())
            except Exception as exc:
                notes.append(f"Could not copy PNG for {chart_name}: {exc}")
        if export_jpg:
            try:
                with Image.open(source) as image:
                    converted = image.convert("RGBA")
                    background = Image.new("RGBA", converted.size, (255, 255, 255, 255))
                    background.alpha_composite(converted)
                    background.convert("RGB").save(folder / f"{base_name}.jpg", "JPEG", quality=92)
            except Exception as exc:
                notes.append(f"Could not export JPG for {chart_name}: {exc}")
    if notes:
        (folder / "image_export_warnings.txt").write_text("\n".join(notes), encoding="utf-8")
    return folder
