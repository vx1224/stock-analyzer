import numpy as np
import pandas as pd
import pytest

from analyzer import indicators as ind
from analyzer.analysis import cagr, money, quarterly_yoy, yoy


def series(vals):
    return pd.Series(vals, index=pd.bdate_range("2024-01-01", periods=len(vals)), dtype=float)


def test_sma():
    s = series([1, 2, 3, 4, 5])
    assert ind.sma(s, 3).tolist()[2:] == [2, 3, 4]


def test_rsi_bounds_and_extremes():
    up = series(np.arange(1, 60))
    assert ind.rsi(up).iloc[-1] == pytest.approx(100)
    down = series(np.arange(60, 1, -1))
    assert ind.rsi(down).iloc[-1] == pytest.approx(0, abs=1e-9)
    rnd = series(100 + np.cumsum(np.random.default_rng(0).normal(size=300)))
    r = ind.rsi(rnd).dropna()
    assert ((r >= 0) & (r <= 100)).all()


def test_macd_positive_in_uptrend():
    s = series(np.linspace(100, 200, 120))
    m = ind.macd(s).iloc[-1]
    assert m.macd > 0 and np.isclose(m["hist"], m.macd - m.signal)


def test_linear_trend_exact_line():
    s = series(np.linspace(100, 125.2, 253))  # 하루 0.1씩 상승
    t = ind.linear_trend(s)
    assert t.sd == pytest.approx(0, abs=1e-9)
    assert t.annual_pct == pytest.approx(0.1 * 252 / 125.2 * 100, rel=1e-6)


def test_last_cross():
    h = series([-1, -1, -1, 1, 1])
    assert ind.last_cross(h) == (1, True)


def test_growth_helpers():
    rev = pd.Series([100, 110, 121], index=["2023", "2024", "2025"], dtype=float)
    assert cagr(rev) == pytest.approx(10)
    assert yoy(rev).iloc[-1] == pytest.approx(10)
    q = pd.Series([100, 120], index=pd.to_datetime(["2025-09-30", "2026-09-30"]), dtype=float)
    assert quarterly_yoy(q) == pytest.approx(20)


def test_money_format():
    assert money(1.5e13, "KRW") == "15.0조"
    assert money(2.3e9, "USD") == "$2.3B"


def test_max_drawdown():
    from analyzer.metrics import max_drawdown
    s = series([100, 120, 60, 90, 130])
    dd, peak, trough = max_drawdown(s)
    assert dd == pytest.approx(-50)
    assert s[peak] == 120 and s[trough] == 60


def test_stochastic_range():
    from analyzer.metrics import stochastic
    c = 100 + np.cumsum(np.random.default_rng(1).normal(size=200))
    px = pd.DataFrame({"Close": c, "High": c + 1, "Low": c - 1}, index=pd.bdate_range("2024-01-01", periods=200))
    k = stochastic(px)["k"].dropna()
    assert ((k >= 0) & (k <= 100)).all()
