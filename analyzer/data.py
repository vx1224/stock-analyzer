"""Yahoo Finance(yfinance)와 FRED에서 데이터를 받는다."""
from __future__ import annotations

import io
import math
import re
from dataclasses import dataclass, field

import pandas as pd
import requests
import yfinance as yf

# 한국어 이름으로 찾기 위한 대표 종목 사전. 6자리 코드는 사전 없이도 조회된다.
KR_NAMES = {
    "삼성전자": "005930.KS", "SK하이닉스": "000660.KS", "LG에너지솔루션": "373220.KS",
    "삼성바이오로직스": "207940.KS", "현대차": "005380.KS", "기아": "000270.KS",
    "셀트리온": "068270.KS", "KB금융": "105560.KS", "신한지주": "055550.KS",
    "하나금융지주": "086790.KS", "NAVER": "035420.KS", "네이버": "035420.KS",
    "카카오": "035720.KS", "POSCO홀딩스": "005490.KS", "포스코홀딩스": "005490.KS",
    "LG화학": "051910.KS", "삼성SDI": "006400.KS", "현대모비스": "012330.KS",
    "삼성물산": "028260.KS", "한화에어로스페이스": "012450.KS", "HD현대중공업": "329180.KS",
    "두산에너빌리티": "034020.KS", "삼성생명": "032830.KS", "삼성화재": "000810.KS",
    "LG전자": "066570.KS", "SK텔레콤": "017670.KS", "KT": "030200.KS", "크래프톤": "259960.KS",
    "에코프로비엠": "247540.KQ", "에코프로": "086520.KQ", "알테오젠": "196170.KQ",
    "HLB": "028300.KQ", "엔비디아": "NVDA", "애플": "AAPL", "마이크로소프트": "MSFT",
    "알파벳": "GOOGL", "구글": "GOOGL", "아마존": "AMZN", "테슬라": "TSLA", "메타": "META",
    "브로드컴": "AVGO", "넷플릭스": "NFLX", "AMD": "AMD", "인텔": "INTC", "TSMC": "TSM",
    "JP모건": "JPM", "버크셔해서웨이": "BRK-B", "코카콜라": "KO", "일라이릴리": "LLY",
}

# 한국은행 기준금리. 금통위 결정 때 갱신한다 (ECOS는 API 키가 필요해 기본값으로 둔다).
BOK_BASE_RATE = {"rate": 3.25, "date": "2026-11-26", "note": "11월 금통위 3.00%→3.25% 인상"}

FRED_SERIES = {"us10": "DGS10", "us2": "DGS2", "ff": "DFF", "kr10": "IRLTLT01KRM156N"}


def resolve(query: str) -> str | None:
    """종목명·티커·6자리 코드를 Yahoo 티커로 바꾼다."""
    q = query.strip()
    if not q:
        return None
    for name, sym in KR_NAMES.items():
        if q.replace(" ", "").upper() == name.upper():
            return sym
    if re.fullmatch(r"\d{6}", q):
        for suffix in (".KS", ".KQ"):
            if not yf.Ticker(q + suffix).history(period="5d").empty:
                return q + suffix
        return None
    if re.fullmatch(r"[A-Za-z.\-]{1,10}|\d{6}\.(KS|KQ)", q):
        if not yf.Ticker(q.upper()).history(period="5d").empty:
            return q.upper()
    try:  # 영문 회사명 검색
        quotes = yf.Search(q, max_results=5).quotes
        eq = [x for x in quotes if x.get("quoteType") == "EQUITY"]
        return (eq or quotes)[0]["symbol"] if quotes else None
    except Exception:
        return None


def _clean(v):
    try:
        f = float(v)
        return None if math.isnan(f) or math.isinf(f) else f
    except (TypeError, ValueError):
        return None


def _row(df: pd.DataFrame | None, names: list[str]) -> pd.Series:
    if df is None or df.empty:
        return pd.Series(dtype=float)
    for n in names:
        if n in df.index:
            s = df.loc[n].astype(float)
            s.index = [str(i)[:4] for i in s.index]
            return s.dropna().sort_index()
    return pd.Series(dtype=float)


@dataclass
class Stock:
    symbol: str
    info: dict
    prices: pd.DataFrame           # Close, High, Low, Volume (수정주가)
    annual: pd.DataFrame           # 행: 연도, 열: 항목
    quarterly_revenue: pd.Series
    quarterly: pd.DataFrame = field(default_factory=pd.DataFrame)   # 행: 분기말, 열: 매출·매출총이익·영업이익·순이익
    benchmark: pd.Series = field(default_factory=lambda: pd.Series(dtype=float))
    benchmark_name: str = ""
    estimates: dict = field(default_factory=dict)  # earnings, revenue, eps_trend, growth (DataFrame)
    recommendations: pd.DataFrame = field(default_factory=pd.DataFrame)
    target_changes: pd.DataFrame = field(default_factory=pd.DataFrame)
    calendar: dict = field(default_factory=dict)
    summary: str = ""
    currency: str = field(init=False)

    def __post_init__(self):
        self.currency = self.info.get("currency") or ("KRW" if self.symbol.endswith((".KS", ".KQ")) else "USD")

    @property
    def name(self) -> str:
        return self.info.get("longName") or self.info.get("shortName") or self.symbol


INFO_KEYS = [
    "longName", "shortName", "sector", "industry", "currency", "marketCap", "trailingPE", "forwardPE",
    "priceToBook", "returnOnEquity", "dividendYield", "beta", "fiftyTwoWeekHigh", "fiftyTwoWeekLow",
    "targetMeanPrice", "targetHighPrice", "targetLowPrice", "recommendationKey", "recommendationMean",
    "numberOfAnalystOpinions", "forwardEps", "trailingEps", "earningsGrowth", "revenueGrowth",
    "grossMargins", "operatingMargins", "profitMargins", "ebitdaMargins", "returnOnAssets", "currentRatio",
    "totalCash", "totalDebt", "enterpriseValue", "enterpriseToEbitda", "pegRatio", "sharesOutstanding",
    "heldPercentInstitutions", "heldPercentInsiders", "payoutRatio", "fullTimeEmployees", "averageVolume",
]


def _safe(fn, default):
    try:
        v = fn()
        return default if v is None else v
    except Exception:
        return default


def benchmark_for(symbol: str) -> tuple[str, str]:
    if symbol.endswith(".KQ"):
        return "^KQ11", "코스닥"
    if symbol.endswith(".KS"):
        return "^KS11", "코스피"
    return "^GSPC", "S&P 500"


def load_stock(symbol: str, period: str = "3y") -> Stock:
    t = yf.Ticker(symbol)
    px = t.history(period=period, auto_adjust=True)
    if px.empty:
        raise ValueError(f"{symbol}: 주가 데이터를 찾지 못했습니다.")
    px = px[["Close", "High", "Low", "Volume"]].dropna(subset=["Close"])
    px.index = px.index.tz_localize(None)
    try:
        raw = t.info or {}
    except Exception:
        raw = {}
    info = {k: (raw.get(k) if isinstance(raw.get(k), str) else _clean(raw.get(k))) for k in INFO_KEYS}

    inc, bal, cf = t.income_stmt, t.balance_sheet, t.cashflow
    annual = pd.DataFrame({
        "매출": _row(inc, ["Total Revenue", "Operating Revenue"]),
        "매출총이익": _row(inc, ["Gross Profit"]),
        "영업이익": _row(inc, ["Operating Income"]),
        "순이익": _row(inc, ["Net Income", "Net Income Common Stockholders"]),
        "자산총계": _row(bal, ["Total Assets"]),
        "부채총계": _row(bal, ["Total Liabilities Net Minority Interest"]),
        "자본총계": _row(bal, ["Stockholders Equity", "Common Stock Equity"]),
        "총차입금": _row(bal, ["Total Debt"]),
        "현금성자산": _row(bal, ["Cash And Cash Equivalents"]),
        "영업현금흐름": _row(cf, ["Operating Cash Flow"]),
        "설비투자": _row(cf, ["Capital Expenditure"]),
        "잉여현금흐름": _row(cf, ["Free Cash Flow"]),
    }).sort_index()
    annual = annual[annual["매출"].notna()] if "매출" in annual and annual["매출"].notna().any() else annual

    q = _safe(lambda: t.quarterly_income_stmt, None)
    quarterly = pd.DataFrame()
    if q is not None and not q.empty:
        def qrow(names):
            for n in names:
                if n in q.index:
                    r = q.loc[n].astype(float)
                    r.index = pd.to_datetime(r.index)
                    return r
            return pd.Series(dtype=float)
        quarterly = pd.DataFrame({"매출": qrow(["Total Revenue", "Operating Revenue"]), "매출총이익": qrow(["Gross Profit"]),
                                  "영업이익": qrow(["Operating Income"]), "순이익": qrow(["Net Income", "Net Income Common Stockholders"])}).sort_index()
        quarterly = quarterly[quarterly["매출"].notna()]
    qrev = quarterly["매출"] if not quarterly.empty else pd.Series(dtype=float)

    bsym, bname = benchmark_for(symbol)
    bench = _safe(lambda: yf.Ticker(bsym).history(period=period, auto_adjust=True)["Close"], pd.Series(dtype=float))
    if len(bench):
        bench.index = bench.index.tz_localize(None).normalize()
    px.index = px.index.normalize()

    est = {
        "earnings": _safe(lambda: t.earnings_estimate, pd.DataFrame()),
        "revenue": _safe(lambda: t.revenue_estimate, pd.DataFrame()),
        "eps_trend": _safe(lambda: t.eps_trend, pd.DataFrame()),
        "growth": _safe(lambda: t.growth_estimates, pd.DataFrame()),
    }
    rec = _safe(lambda: t.recommendations, pd.DataFrame())
    ud = _safe(lambda: t.upgrades_downgrades, pd.DataFrame())
    if isinstance(ud, pd.DataFrame) and not ud.empty:
        ud = ud.sort_index(ascending=False).head(15)
    cal = _safe(lambda: t.calendar, {})
    return Stock(symbol, info, px, annual, qrev, quarterly, bench, bname, est,
                 rec if isinstance(rec, pd.DataFrame) else pd.DataFrame(),
                 ud if isinstance(ud, pd.DataFrame) else pd.DataFrame(),
                 cal if isinstance(cal, dict) else {}, raw.get("longBusinessSummary") or "")


def load_fred(series_id: str, start: str = "2022-01-01") -> pd.Series:
    url = f"https://fred.stlouisfed.org/graph/fredgraph.csv?id={series_id}&cosd={start}"
    r = requests.get(url, timeout=20)
    r.raise_for_status()
    df = pd.read_csv(io.StringIO(r.text))
    df.columns = ["date", "value"]
    df["value"] = pd.to_numeric(df["value"], errors="coerce")
    df = df.dropna()
    return pd.Series(df["value"].to_numpy(), index=pd.to_datetime(df["date"]), name=series_id)


def load_rates() -> dict[str, pd.Series]:
    return {k: load_fred(v) for k, v in FRED_SERIES.items()}
