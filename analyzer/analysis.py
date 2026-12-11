"""재무 지표, 성장률, 금리 비교, 신호 점수판."""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from . import indicators as ind
from .data import Stock


def money(v: float | None, currency: str) -> str:
    if v is None or pd.isna(v):
        return "–"
    a, s = abs(v), "-" if v < 0 else ""
    if currency == "KRW":
        if a >= 1e12:
            return f"{s}{a / 1e12:,.{0 if a >= 1e14 else 1}f}조"
        if a >= 1e8:
            return f"{s}{a / 1e8:,.0f}억"
        return f"{s}{a:,.0f}원"
    if a >= 1e12:
        return f"{s}${a / 1e12:.2f}T"
    if a >= 1e9:
        return f"{s}${a / 1e9:.1f}B"
    if a >= 1e6:
        return f"{s}${a / 1e6:.0f}M"
    return f"{s}${a:,.2f}"


def price(v: float | None, currency: str) -> str:
    if v is None or pd.isna(v):
        return "–"
    return f"{v:,.0f}원" if currency == "KRW" else f"${v:,.2f}"


def pct(v: float | None, d: int = 1, sign: bool = True) -> str:
    if v is None or pd.isna(v) or not np.isfinite(v):
        return "–"
    return f"{v:+.{d}f}%" if sign else f"{v:.{d}f}%"


@dataclass
class Valuation:
    per: float | None
    pbr: float | None
    roe: float | None


def valuation(st: Stock) -> Valuation:
    i, a = st.info, st.annual
    last = a.index[-1] if len(a) else None
    ni = a["순이익"].get(last) if last else None
    eq = a["자본총계"].dropna().iloc[-1] if "자본총계" in a and a["자본총계"].notna().any() else None
    per = i.get("trailingPE") or (i["marketCap"] / ni if i.get("marketCap") and ni and ni > 0 else None)
    pbr = i.get("priceToBook") or (i["marketCap"] / eq if i.get("marketCap") and eq else None)
    roe = i["returnOnEquity"] * 100 if i.get("returnOnEquity") is not None else (ni / eq * 100 if ni and eq else None)
    return Valuation(per, pbr, roe)


def financial_table(st: Stock, years: int = 4) -> pd.DataFrame:
    """표시용 재무제표(문자열). 행: 항목, 열: 연도."""
    a = st.annual.tail(years)
    rows = {}
    for col in a.columns:
        if a[col].notna().any():
            rows[col] = [money(v, st.currency) for v in a[col]]
        if col == "영업이익" and a[col].notna().any():
            rows["  영업이익률"] = [pct(o / r * 100, sign=False) if r else "–" for o, r in zip(a["영업이익"], a["매출"])]
        if col == "순이익" and a[col].notna().any():
            rows["  순이익률"] = [pct(n / r * 100, sign=False) if r else "–" for n, r in zip(a["순이익"], a["매출"])]
        if col == "자본총계" and "부채총계" in a and a["부채총계"].notna().any():
            rows["  부채비율"] = [pct(l / e * 100, sign=False) if e else "–" for l, e in zip(a["부채총계"], a["자본총계"])]
    return pd.DataFrame(rows, index=a.index).T


def yoy(s: pd.Series) -> pd.Series:
    s = s.dropna()
    return (s / s.shift(1).abs() - 1) * 100


def cagr(s: pd.Series) -> float | None:
    s = s.dropna()
    if len(s) < 2 or s.iloc[0] <= 0 or s.iloc[-1] <= 0:
        return None
    return ((s.iloc[-1] / s.iloc[0]) ** (1 / (len(s) - 1)) - 1) * 100


def quarterly_yoy(q: pd.Series) -> float | None:
    """최근 분기와 1년 전 같은 분기(±25일)를 비교한다."""
    if q.empty:
        return None
    last = q.index[-1]
    prev = [d for d in q.index if abs((last - d).days - 365) < 25]
    return (q[last] / q[prev[0]] - 1) * 100 if prev else None


@dataclass
class Signal:
    name: str
    score: int  # -1, 0, 1
    text: str


def signals(st: Stock, rates: dict[str, pd.Series], val: Valuation) -> list[Signal]:
    c = st.prices["Close"]
    last = c.iloc[-1]
    ma200 = ind.sma(c, 200).iloc[-1]
    tr = ind.linear_trend(c.tail(252))
    r = ind.rsi(c).iloc[-1]
    m = ind.macd(c).iloc[-1]
    tgt = st.info.get("targetMeanPrice")
    up = (tgt / last - 1) * 100 if tgt else None
    rev = st.annual["매출"] if "매출" in st.annual else pd.Series(dtype=float)
    g = cagr(rev.tail(4))
    last_yoy = yoy(rev).iloc[-1] if len(rev.dropna()) >= 2 else None
    us10 = rates.get("us10", pd.Series(dtype=float))
    d3 = (us10.iloc[-1] - us10[us10.index <= us10.index[-1] - pd.Timedelta(days=90)].iloc[-1]) if len(us10) > 70 else 0.0
    per = val.per or 0

    out = []
    s = (1 if last > ma200 else -1) + (1 if tr.annual_pct > 8 else -1 if tr.annual_pct < -8 else 0) if pd.notna(ma200) else 0
    out.append(Signal("추세", int(np.sign(s)), f"200일선 {'위' if last > ma200 else '아래'}({pct((last / ma200 - 1) * 100)}), 1년 추세 연 {pct(tr.annual_pct, 0)}"))
    s = (1 if m.macd > m.signal else -1) + (-1 if r > 70 else 1 if r < 30 else 0)
    out.append(Signal("모멘텀", int(np.sign(s)), f"MACD {'상향' if m.macd > m.signal else '하향'}, RSI {r:.1f}{' 과열' if r > 70 else ' 과매도' if r < 30 else ''}"))
    out.append(Signal("밸류에이션", 0 if up is None else 1 if up > 15 else -1 if up < 0 else 0,
                      "목표가 데이터 없음" if up is None else f"평균 목표가까지 {pct(up)}" + (f", PER {per:.1f}배" if per else "")))
    s = (1 if (g or 0) > 10 else -1 if (g or 0) < 0 else 0) + (0 if (last_yoy or 0) > 0 else -1)
    out.append(Signal("성장", int(np.sign(s)), f"매출 CAGR {pct(g)}, 최근 연도 매출 {pct(last_yoy)}"))
    s = -1 if d3 > 0.15 and per > 25 else 1 if d3 < -0.15 else 0
    out.append(Signal("금리", s, f"미 10년물 3개월 {d3 * 100:+.0f}bp" + (", PER이 높아 금리에 민감" if per > 25 else "")))
    return out
