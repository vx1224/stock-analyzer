"""수익률·위험지표, 추가 기술적 지표, 금리 민감도, 밸류에이션 시나리오, PER 밴드."""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from .data import Stock

PERIODS = [("1주", 5), ("1개월", 21), ("3개월", 63), ("6개월", 126), ("연초 이후", "ytd"), ("1년", 252), ("3년", "all")]


def _ret(s: pd.Series, n) -> float | None:
    s = s.dropna()
    if s.empty:
        return None
    if n == "ytd":
        base = s[s.index < pd.Timestamp(s.index[-1].year, 1, 1)]
        return (s.iloc[-1] / base.iloc[-1] - 1) * 100 if len(base) else None
    if n == "all":
        return (s.iloc[-1] / s.iloc[0] - 1) * 100
    return (s.iloc[-1] / s.iloc[-n - 1] - 1) * 100 if len(s) > n else None


def returns_table(st: Stock) -> pd.DataFrame:
    rows = []
    for label, n in PERIODS:
        a, b = _ret(st.prices["Close"], n), _ret(st.benchmark, n)
        rows.append({"기간": label, "종목": a, st.benchmark_name or "지수": b,
                     "초과수익": (a - b) if a is not None and b is not None else None})
    return pd.DataFrame(rows).set_index("기간")


def max_drawdown(s: pd.Series) -> tuple[float, pd.Timestamp | None, pd.Timestamp | None]:
    s = s.dropna()
    if s.empty:
        return 0.0, None, None
    dd = s / s.cummax() - 1
    trough = dd.idxmin()
    peak = s[:trough].idxmax()
    return float(dd.min() * 100), peak, trough


@dataclass
class Risk:
    vol: float          # 연환산 변동성(%)
    mdd_1y: float
    mdd_all: float
    mdd_peak: pd.Timestamp | None
    mdd_trough: pd.Timestamp | None
    sharpe: float | None
    beta: float | None
    corr: float | None
    bench_vol: float | None


def risk_metrics(st: Stock, rf_pct: float = 0.0) -> Risk:
    c = st.prices["Close"]
    r = c.pct_change().dropna().tail(252)
    vol = float(r.std() * np.sqrt(252) * 100)
    ann = (c.iloc[-1] / c.iloc[-min(len(c), 253)] - 1) * 100
    sharpe = (ann - rf_pct) / vol if vol else None
    beta = corr = bvol = None
    if len(st.benchmark):
        br = st.benchmark.pct_change()
        j = pd.concat([c.pct_change(), br], axis=1, join="inner").dropna().tail(252)
        j.columns = ["s", "b"]
        if len(j) > 60:
            beta = float(j.s.cov(j.b) / j.b.var())
            corr = float(j.s.corr(j.b))
            bvol = float(j.b.std() * np.sqrt(252) * 100)
    m1, _, _ = max_drawdown(c.tail(252))
    ma, p, t = max_drawdown(c)
    return Risk(vol, m1, ma, p, t, sharpe, beta, corr, bvol)


def stochastic(px: pd.DataFrame, n: int = 14, d: int = 3) -> pd.DataFrame:
    lo, hi = px["Low"].rolling(n).min(), px["High"].rolling(n).max()
    k = (px["Close"] - lo) / (hi - lo).replace(0, np.nan) * 100
    return pd.DataFrame({"k": k, "d": k.rolling(d).mean()})


def atr(px: pd.DataFrame, n: int = 14) -> pd.Series:
    pc = px["Close"].shift()
    tr = pd.concat([px["High"] - px["Low"], (px["High"] - pc).abs(), (px["Low"] - pc).abs()], axis=1).max(axis=1)
    return tr.ewm(alpha=1 / n, adjust=False).mean()


def ma_alignment(c: pd.Series) -> str:
    m = [c.rolling(n).mean().iloc[-1] for n in (5, 20, 60, 120)]
    if any(pd.isna(m)):
        return "판단 불가"
    if m[0] > m[1] > m[2] > m[3]:
        return "정배열 (5>20>60>120일선)"
    if m[0] < m[1] < m[2] < m[3]:
        return "역배열 (5<20<60<120일선)"
    return "혼조 (이동평균 배열이 섞여 있음)"


def levels(px: pd.DataFrame) -> list[tuple[str, float]]:
    """지지·저항 후보: 피벗 포인트와 20·60일 고저."""
    h, l, c = px["High"].iloc[-1], px["Low"].iloc[-1], px["Close"].iloc[-1]
    p = (h + l + c) / 3
    out = [("2차 저항 (피벗)", p + (h - l)), ("1차 저항 (피벗)", 2 * p - l), ("피벗", p),
           ("1차 지지 (피벗)", 2 * p - h), ("2차 지지 (피벗)", p - (h - l)),
           ("20일 고가", px["High"].tail(20).max()), ("20일 저가", px["Low"].tail(20).min()),
           ("60일 고가", px["High"].tail(60).max()), ("60일 저가", px["Low"].tail(60).min())]
    return sorted(out, key=lambda x: -x[1])


@dataclass
class RateSensitivity:
    beta_10bp: float | None   # 미 10년물 10bp 상승 시 주간 수익률(%)
    corr: float | None
    n: int


def rate_sensitivity(st: Stock, us10: pd.Series, weeks: int = 104) -> RateSensitivity:
    s = st.prices["Close"].resample("W-FRI").last().pct_change() * 100
    y = us10.resample("W-FRI").last().diff() * 100  # bp
    j = pd.concat([s, y], axis=1, join="inner").dropna().tail(weeks)
    if len(j) < 30:
        return RateSensitivity(None, None, len(j))
    j.columns = ["s", "y"]
    b = j.s.cov(j.y) / j.y.var()
    return RateSensitivity(float(b * 10), float(j.s.corr(j.y)), len(j))


def _est(st: Stock, key: str, period: str, col: str = "avg"):
    df = st.estimates.get(key)
    try:
        v = float(df.loc[period, col])
        return None if np.isnan(v) else v
    except Exception:
        return None


@dataclass
class Scenario:
    name: str
    eps: float
    per: float
    price: float
    upside: float


def scenarios(st: Stock) -> tuple[list[Scenario], str]:
    """내년(+1y) 추정 EPS × 올해(0y) 기준 PER. 약세·강세는 EPS 범위와 PER ±20%·+10%."""
    last = st.prices["Close"].iloc[-1]
    e0 = _est(st, "earnings", "0y")
    e1, lo, hi = (_est(st, "earnings", "+1y", c) for c in ("avg", "low", "high"))
    if not (e0 and e1 and e0 > 0 and e1 > 0):
        return [], "컨센서스 EPS 추정치가 없어 시나리오를 계산하지 않았습니다."
    per0 = last / e0
    rows = []
    for name, eps, mult in [("약세", lo or e1, .8), ("기본", e1, 1.0), ("강세", hi or e1, 1.1)]:
        p = eps * per0 * mult
        rows.append(Scenario(name, eps, per0 * mult, p, (p / last - 1) * 100))
    note = (f"올해 추정 EPS 기준 PER {per0:.1f}배를 내년 추정 EPS에 적용했습니다. "
            "약세는 최저 추정 EPS에 PER 20% 할인, 강세는 최고 추정 EPS에 PER 10% 할증을 가정했습니다.")
    return rows, note


def per_band(st: Stock) -> tuple[pd.Series, list[float]] | None:
    """연간 순이익(최근은 분기 합산 TTM)/현재 주식수로 EPS를 만들고, 공시 시차를 두고 적용한 PER 밴드."""
    sh = st.info.get("sharesOutstanding")
    ni = st.annual.get("순이익")
    if not sh or ni is None or ni.dropna().empty:
        return None
    eps = (ni.dropna() / sh)
    idx = st.prices.index
    trailing = pd.Series(np.nan, index=idx)
    for y, v in eps.items():
        trailing[idx >= pd.Timestamp(int(y) + 1, 3, 31)] = v
    first = pd.Timestamp(int(eps.index[0]) + 1, 3, 31)
    trailing[idx < first] = eps.iloc[0]
    q = st.quarterly["순이익"].dropna() if "순이익" in st.quarterly else pd.Series(dtype=float)
    for i in range(3, len(q)):  # 분기 실적이 4개 쌓이면 최근 12개월(TTM) EPS로 갱신 (분기말 45일 뒤 적용)
        win = q.iloc[i - 3:i + 1]
        if (win.index[-1] - win.index[0]).days < 300:
            trailing[idx >= win.index[-1] + pd.Timedelta(days=45)] = win.sum() / sh
    trailing = trailing.where(trailing > 0)
    per = (st.prices["Close"] / trailing).dropna()
    if per.empty:
        return None
    med = float(per.tail(252).median())
    mults = [round(med * k, 1 if med < 10 else 0) for k in (.6, .8, 1.0, 1.2, 1.4)]
    return trailing, mults
