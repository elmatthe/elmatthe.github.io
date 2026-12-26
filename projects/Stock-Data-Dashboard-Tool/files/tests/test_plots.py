from pathlib import Path
import shutil
import sys

import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))

from plots import (  # noqa: E402
    plot_correlation_heatmap,
    plot_drawdowns,
    plot_risk_return_scatter,
    plot_rolling_correlation_vs_benchmark,
    plot_rolling_volatility,
)


def temp_plot_dir(name: str) -> Path:
    path = Path(__file__).resolve().parents[2] / "files" / "run-temp" / name
    if path.exists():
        shutil.rmtree(path)
    path.mkdir(parents=True)
    return path


def sample_prices() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "AAPL": [100.0, 102.0, 101.0, 105.0, 107.0],
            "MSFT": [200.0, 204.0, 208.0, 212.0, 214.0],
        },
        index=pd.date_range("2024-01-01", periods=5),
    )


def sample_metrics() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "Ticker": ["AAPL", "MSFT"],
            "Annualized Return": [0.12, 0.10],
            "Annualized Volatility": [0.20, 0.18],
            "Sharpe Ratio": [0.60, 0.55],
        }
    )


def test_risk_return_scatterplot_creates_png():
    folder = temp_plot_dir("plot-risk-return")
    path = plot_risk_return_scatter(sample_metrics(), str(folder / "risk_return.png"))
    assert Path(path).exists()


def test_drawdown_chart_creates_png():
    folder = temp_plot_dir("plot-drawdown")
    path = plot_drawdowns(sample_prices(), str(folder / "drawdown.png"))
    assert Path(path).exists()


def test_rolling_volatility_chart_creates_png():
    folder = temp_plot_dir("plot-rolling-vol")
    returns = sample_prices().pct_change(fill_method=None)
    path = plot_rolling_volatility(returns, 252, str(folder / "rolling_vol.png"), window=2, window_label="2-day window")
    assert Path(path).exists()


def test_rolling_correlation_chart_creates_png():
    folder = temp_plot_dir("plot-rolling-corr")
    returns = sample_prices().pct_change(fill_method=None)
    path = plot_rolling_correlation_vs_benchmark(returns, "AAPL", str(folder / "rolling_corr.png"), window=2, window_label="2-day window")
    assert Path(path).exists()


def test_correlation_heatmap_creates_png():
    folder = temp_plot_dir("plot-corr")
    corr = sample_prices().pct_change(fill_method=None).corr()
    path = plot_correlation_heatmap(corr, str(folder / "corr.png"))
    assert Path(path).exists()


def _lines(monkeypatch, draw):
    """{ticker: values} of the lines a chart function draws."""
    import numpy as np
    import plots
    drawn = {}

    def keep(*_args, **_kwargs):
        for line in plots.plt.gca().get_lines():
            drawn[line.get_label()] = np.ma.filled(np.ma.asarray(line.get_ydata(), dtype=float), np.nan)
    monkeypatch.setattr(plots.plt, "savefig", keep)
    draw()
    return drawn


def test_rolling_volatility_counts_each_tickers_own_returns(monkeypatch, tmp_path):
    """SD-07: one market's week ends on Fridays and the other's on Thursdays, so their dates never
    meet. A window of 26 rows of the common table held only 13 returns of each."""
    import math
    import statistics
    fridays = pd.date_range("2022-01-07", periods=120, freq="7D")
    fri = pd.Series([100 + 9 * math.sin(k / 3) + 0.4 * (k % 5) for k in range(120)], index=fridays)
    thu = pd.Series([60 + 4 * math.sin(k / 5) + 0.7 * (k % 3) for k in range(120)], index=fridays - pd.Timedelta(days=1))
    returns = pd.concat({"FRI": fri.pct_change(), "THU": thu.pct_change()}, axis=1).sort_index()
    drawn = _lines(monkeypatch, lambda: plot_rolling_volatility(returns, 52, str(tmp_path / "v.png"), window=26, window_label="26-week window"))
    for ticker, series in (("FRI", fri), ("THU", thu)):
        own = [b / a - 1 for a, b in zip(series.iloc[:-1], series.iloc[1:])]
        values = drawn[ticker]
        shown = [k for k, v in enumerate(values) if not math.isnan(v)]
        assert values[shown[-1]] == pytest.approx(statistics.stdev(own[-26:]) * math.sqrt(52), rel=1e-9), ticker
        # The first point needs half a window of the ticker's own returns, and the line has no holes.
        assert values[shown[0]] == pytest.approx(statistics.stdev(own[:13]) * math.sqrt(52), rel=1e-9), ticker
        assert shown == list(range(shown[0], shown[-1] + 1)), ticker
