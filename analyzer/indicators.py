"""기술적 지표. 모두 pandas Series를 받아 같은 인덱스의 Series를 돌려준다."""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd


def sma(close: pd.Series, n: int) -> pd.Series:
    return close.rolling(n).mean()


def rsi(close: pd.Series, n: int = 14) -> pd.Series:
    """Wilder 방식 RSI."""
    d = close.diff()
    gain = d.clip(lower=0).ewm(alpha=1 / n, adjust=False, min_periods=n).mean()
    loss = (-d.clip(upper=0)).ewm(alpha=1 / n, adjust=False, min_periods=n).mean()
    rs = gain / loss.replace(0, np.nan)
    out = 100 - 100 / (1 + rs)
    return out.where(loss != 0, 100.0).where(gain.notna())


def macd(close: pd.Series, fast: int = 12, slow: int = 26, signal: int = 9) -> pd.DataFrame:
    line = close.ewm(span=fast, adjust=False).mean() - close.ewm(span=slow, adjust=False).mean()
    sig = line.ewm(span=signal, adjust=False).mean()
    df = pd.DataFrame({"macd": line, "signal": sig, "hist": line - sig})
    df.iloc[: slow + signal - 2] = np.nan
    return df


def bollinger(close: pd.Series, n: int = 20, k: float = 2.0) -> pd.DataFrame:
    m = close.rolling(n).mean()
    sd = close.rolling(n).std(ddof=0)
    return pd.DataFrame({"mid": m, "upper": m + k * sd, "lower": m - k * sd})


@dataclass
class Trend:
    line: pd.Series        # 회귀 추세선 값
    sd: float              # 잔차 표준편차
    annual_pct: float      # 연율 기울기(%)
    z_now: float           # 현재가가 추세선에서 몇 σ 떨어졌는지


def linear_trend(close: pd.Series) -> Trend:
    """종가에 직선을 맞추고 ±σ 채널과 연율 기울기를 계산한다."""
    y = close.to_numpy(dtype=float)
    x = np.arange(len(y))
    b, a = np.polyfit(x, y, 1)
    fit = a + b * x
    sd = float(np.std(y - fit))
    annual = b * 252 / fit[-1] * 100 if fit[-1] else float("nan")
    z = (y[-1] - fit[-1]) / sd if sd else 0.0
    return Trend(pd.Series(fit, index=close.index), sd, float(annual), float(z))


def last_cross(hist: pd.Series, lookback: int = 30) -> tuple[int, bool] | None:
    """최근 lookback 거래일 안의 MACD 교차. (며칠 전, 골든크로스 여부)"""
    h = hist.dropna().iloc[-(lookback + 1):]
    s = np.sign(h.to_numpy())
    for i in range(len(s) - 1, 0, -1):
        if s[i] != s[i - 1] and s[i] != 0:
            return len(s) - 1 - i, bool(s[i] > 0)
    return None
