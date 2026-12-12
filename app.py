"""종목 분석 리포트 (Streamlit).

종목명·티커·6자리 코드를 입력하면 주가 추세, 기술적 지표, 재무제표, 성장률,
밸류에이션, 금리 환경, 컨센서스 전망을 한 화면에 보여준다.  실행: streamlit run app.py
"""
from __future__ import annotations

import datetime as dt

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st
from plotly.subplots import make_subplots

from analyzer import indicators as ind
from analyzer import metrics as M
from analyzer.analysis import (cagr, financial_table, money, pct, price, quarterly_yoy, signals, valuation, yoy)
from analyzer.data import BOK_BASE_RATE, KR_NAMES, load_rates, load_stock, resolve

st.set_page_config(page_title="종목 분석 리포트", page_icon="📈", layout="wide")

ACC, UP, DN, INK, MUTE, GRID = "#1d2bd8", "#c62a26", "#1260bd", "#111214", "#4b4f58", "#e3e5e9"
MA_COL = {5: "#7a7f8a", 20: "#d98200", 60: "#12936d", 120: "#9a3fd1"}

st.markdown("""
<style>
html, body, [class*="css"] { font-size: 16px; }
h1 { font-size: 2.6rem !important; line-height: 1.1 !important; }
.finding { font-size: 1.25rem; line-height: 1.5; margin: .3rem 0 1rem; max-width: 70ch; }
.note { color: #4b4f58; font-size: .92rem; }
.read { background: #eef0f3; border-radius: 8px; padding: .75rem 1rem; margin: .4rem 0 .8rem; line-height: 1.6; }
.up { color: #c62a26; } .dn { color: #1260bd; }
.box { border-top: 3px solid #111214; padding-top: .5rem; }
.box ul { margin: .3rem 0 0 1.1rem; padding: 0; } .box li { margin: .25rem 0; }
[data-testid="stMetricValue"] { font-size: 1.45rem; }
[data-testid="stMetricLabel"] p { color: #4b4f58; }
.stTabs [data-baseweb="tab"] p { font-size: 1.05rem; font-weight: 600; }
table.t { width: 100%; border-collapse: collapse; font-size: .95rem; }
table.t td, table.t th { padding: 7px 8px; border-bottom: 1px solid #e3e5e9; text-align: right; }
table.t td:first-child, table.t th:first-child { text-align: left; }
table.t th { border-bottom: 2px solid #111214; font-weight: 600; }
</style>""", unsafe_allow_html=True)


@st.cache_data(ttl=3600, show_spinner=False)
def get_stock(sym: str):
    return load_stock(sym)


@st.cache_data(ttl=6 * 3600, show_spinner=False)
def get_rates():
    return load_rates()


@st.cache_data(ttl=24 * 3600, show_spinner=False)
def get_symbol(q: str):
    return resolve(q)


def layout(fig: go.Figure, h: int, legend: bool = True) -> go.Figure:
    fig.update_layout(height=h, margin=dict(l=8, r=8, t=30 if legend else 10, b=8), plot_bgcolor="white", paper_bgcolor="white",
                      font=dict(color=INK, size=13), hovermode="x unified", showlegend=legend,
                      legend=dict(orientation="h", y=1.02, x=0, yanchor="bottom", font=dict(size=13)))
    fig.update_xaxes(gridcolor=GRID, linecolor=GRID, tickfont=dict(color=MUTE))
    fig.update_yaxes(gridcolor=GRID, linecolor=GRID, tickfont=dict(color=MUTE), side="right")
    return fig


def html_table(df: pd.DataFrame, fmt=None, color_cols=()) -> str:
    """간단한 HTML 표. fmt(v, col) -> str, color_cols 값은 부호에 따라 색칠."""
    fmt = fmt or (lambda v, c: "–" if v is None or (isinstance(v, float) and np.isnan(v)) else str(v))
    head = "".join(f"<th>{c}</th>" for c in [df.index.name or ""] + list(df.columns))
    body = ""
    for i, r in df.iterrows():
        cells = ""
        for c in df.columns:
            v = r[c]
            cl = ""
            if c in color_cols and isinstance(v, (int, float)) and not pd.isna(v):
                cl = " class='up'" if v > 0 else " class='dn'" if v < 0 else ""
            cells += f"<td{cl}>{fmt(v, c)}</td>"
        body += f"<tr><td>{i}</td>{cells}</tr>"
    return f"<table class='t'><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table>"


def read(txt: str):
    st.markdown(f"<div class='read'>{txt}</div>", unsafe_allow_html=True)


def note(txt: str):
    st.markdown(f"<p class='note'>{txt}</p>", unsafe_allow_html=True)


def num(v, d=1, suf=""):
    return "–" if v is None or pd.isna(v) else f"{v:,.{d}f}{suf}"


# ---------------- 입력 ----------------
st.markdown("### 종목 분석 리포트")
c1, c2 = st.columns([3, 2])
with c1:
    query = st.text_input("종목명, 티커 또는 6자리 코드", value=st.query_params.get("q", "삼성전자"),
                          placeholder="예: 삼성전자, 005930, NVDA, Apple")
with c2:
    pick = st.selectbox("자주 찾는 종목", ["직접 입력"] + list(KR_NAMES.keys()))
if pick != "직접 입력":
    query = pick

sym = get_symbol(query) if query else None
if not sym:
    st.error(f"'{query}'에 해당하는 종목을 찾지 못했습니다. 티커(예: AAPL)나 6자리 코드(예: 005930)로 입력해 보세요.")
    st.stop()
st.query_params["q"] = query

try:
    with st.spinner(f"{sym} 데이터를 불러오는 중…"):
        S = get_stock(sym)
        R = get_rates()
except Exception as e:  # 네트워크·데이터 오류
    st.error(f"데이터를 불러오지 못했습니다: {e}")
    st.stop()

# ---------------- 공통 계산 ----------------
I, cur, px = S.info, S.currency, S.prices
c = px["Close"]
last, prev = c.iloc[-1], c.iloc[-2]
V = valuation(S)
tr1 = ind.linear_trend(c.tail(252))
rsi_s = ind.rsi(c)
r_now = rsi_s.iloc[-1]
md = ind.macd(c)
tgt = I.get("targetMeanPrice")
upside = (tgt / last - 1) * 100 if tgt else None
krname = next((k for k, v in KR_NAMES.items() if v == sym), None)
us10, us2, ff, kr10 = R["us10"], R["us2"], R["ff"], R["kr10"]
d3 = us10.iloc[-1] - us10[us10.index <= us10.index[-1] - pd.Timedelta(days=90)].iloc[-1]
RK = M.risk_metrics(S, rf_pct=(kr10.iloc[-1] if cur == "KRW" else ff.iloc[-1]))
A = S.annual.tail(4)
col = lambda df, k: df[k] if k in df else pd.Series(dtype=float)
rev, op, ni = col(A, "매출"), col(A, "영업이익"), col(A, "순이익")
op_m = (op / rev * 100).dropna()
debt_ratio = (col(A, "부채총계") / col(A, "자본총계") * 100).dropna()
net_cash = (I.get("totalCash") or 0) - (I.get("totalDebt") or 0) if I.get("totalCash") is not None else None
ref10 = kr10.iloc[-1] if cur == "KRW" else us10.iloc[-1]
ey = 100 / V.per if V.per and V.per > 0 else None
E = S.estimates


def est(key, period, colname="avg"):
    try:
        v = float(E[key].loc[period, colname])
        return None if np.isnan(v) else v
    except Exception:
        return None


rev_next = est("revenue", "+1y", "growth")
eps_now, eps_90 = est("eps_trend", "0y", "current"), est("eps_trend", "0y", "90daysAgo")
eps_rev = (eps_now / eps_90 - 1) * 100 if eps_now and eps_90 else None
align = M.ma_alignment(c)
ma200 = ind.sma(c, 200).iloc[-1]

# ---------------- 헤더 ----------------
st.caption(f"{sym} · {S.name} · {I.get('sector') or ''}{(' · ' + I['industry']) if I.get('industry') else ''}")
st.title(krname or S.name)
chg = (last / prev - 1) * 100
st.markdown(f"<span style='font-size:2rem;font-weight:600'>{price(last, cur)}</span> "
            f"<span class='{'up' if chg > 0 else 'dn'}' style='font-size:1.2rem'>{'▲' if chg > 0 else '▼'} {pct(chg, 2)}</span> "
            f"<span class='note'>{c.index[-1]:%Y-%m-%d} 종가 · 벤치마크 {S.benchmark_name}</span>", unsafe_allow_html=True)
trend_word = "상승" if tr1.annual_pct > 8 else "하락" if tr1.annual_pct < -8 else "횡보"
finding = (f"1년 회귀 추세는 {trend_word}(연 {pct(tr1.annual_pct, 0)}), 이동평균은 {align.split(' ')[0]}, "
           f"RSI {r_now:.0f}입니다.")
if upside is not None:
    finding += f" 애널리스트 평균 목표가는 현재가보다 {abs(upside):.0f}% {'높고' if upside >= 0 else '낮고'}"
    finding += f", 올해 EPS 추정치는 90일 전보다 {pct(eps_rev)} 바뀌었습니다." if eps_rev is not None else "."
st.markdown(f"<p class='finding'>{finding}</p>", unsafe_allow_html=True)

# 투자 포인트 / 리스크 (규칙 기반)
pts, rsk = [], []
g_all = cagr(rev)
if rev_next is not None and rev_next > .1:
    pts.append(f"컨센서스 기준 내년 매출 {pct(rev_next * 100)} 성장 전망")
elif g_all and g_all > 10:
    pts.append(f"최근 {len(rev) - 1}년 매출 연평균 {pct(g_all)} 성장")
if len(op_m) and op_m.iloc[-1] > 20:
    pts.append(f"영업이익률 {op_m.iloc[-1]:.1f}%로 높은 수익성")
if len(op_m) >= 2 and op_m.iloc[-1] < op_m.iloc[-2] - 3:
    rsk.append(f"영업이익률 하락 ({op_m.iloc[-2]:.1f}% → {op_m.iloc[-1]:.1f}%)")
if eps_rev is not None:
    (pts if eps_rev > 3 else rsk if eps_rev < -3 else []).append(f"올해 EPS 추정치 90일간 {pct(eps_rev)} 수정")
if upside is not None and upside > 15:
    pts.append(f"평균 목표가 대비 상승 여력 {pct(upside, 0)}")
if I.get("forwardPE") and I["forwardPE"] > 40:
    rsk.append(f"선행 PER {I['forwardPE']:.0f}배로 높은 밸류에이션")
if net_cash is not None and net_cash > 0:
    pts.append(f"순현금 {money(net_cash, cur)}으로 재무 여력 충분")
if len(debt_ratio) and debt_ratio.iloc[-1] > 200:
    rsk.append(f"부채비율 {debt_ratio.iloc[-1]:.0f}%")
if align.startswith("정배열"):
    pts.append("이동평균 정배열로 상승 추세 유지")
if pd.notna(ma200) and last < ma200:
    rsk.append(f"200일선 아래({pct((last / ma200 - 1) * 100)})에서 거래")
if RK.vol > 40:
    rsk.append(f"연 변동성 {RK.vol:.0f}%, 1년 최대낙폭 {RK.mdd_1y:.0f}%")
if ey is not None and ey < ref10:
    rsk.append(f"이익수익률 {ey:.1f}%가 10년물 금리 {ref10:.2f}%보다 낮음")
L, Rr = st.columns(2)
L.markdown("<div class='box'><b>투자 포인트</b><ul>" + "".join(f"<li>{p}</li>" for p in pts[:4] or ["뚜렷한 긍정 요인 없음"]) + "</ul></div>", unsafe_allow_html=True)
Rr.markdown("<div class='box'><b>리스크</b><ul>" + "".join(f"<li>{p}</li>" for p in rsk[:4] or ["뚜렷한 위험 요인 없음"]) + "</ul></div>", unsafe_allow_html=True)
note("데이터에서 정해진 규칙으로 뽑은 요약입니다.")

nxt = S.calendar.get("Earnings Date")
nxt = nxt[0] if isinstance(nxt, list) and nxt else nxt
k = st.columns(6)
k[0].metric("시가총액", money(I.get("marketCap"), cur))
k[1].metric("PER", num(V.per), f"선행 {I['forwardPE']:.1f}" if I.get("forwardPE") else None, delta_color="off", delta_arrow="off")
k[2].metric("PBR", num(V.pbr, 2))
k[3].metric("EV/EBITDA", num(I.get("enterpriseToEbitda")))
k[4].metric("ROE", pct(V.roe, sign=False), f"ROA {I['returnOnAssets'] * 100:.1f}%" if I.get("returnOnAssets") else None, delta_color="off", delta_arrow="off")
k[5].metric("다음 실적 발표", nxt.strftime("%Y-%m-%d") if isinstance(nxt, dt.date) else "–")
k = st.columns(6)
k[0].metric("영업이익률", pct(I["operatingMargins"] * 100, sign=False) if I.get("operatingMargins") is not None else "–", "최근 12개월", delta_color="off", delta_arrow="off")
k[1].metric("배당수익률", f"{I['dividendYield']:.2f}%" if I.get("dividendYield") is not None else "–",
            f"배당성향 {I['payoutRatio'] * 100:.0f}%" if I.get("payoutRatio") else None, delta_color="off", delta_arrow="off")
k[2].metric("베타 (1년)", num(RK.beta, 2), f"{S.benchmark_name} 대비", delta_color="off", delta_arrow="off")
k[3].metric("연 변동성", num(RK.vol, 0, "%"), f"지수 {RK.bench_vol:.0f}%" if RK.bench_vol else None, delta_color="off", delta_arrow="off")
hi52 = I.get("fiftyTwoWeekHigh") or c.tail(252).max()
lo52 = I.get("fiftyTwoWeekLow") or c.tail(252).min()
k[4].metric("52주 고점", price(hi52, cur), f"고점 대비 {pct((last / hi52 - 1) * 100)}", delta_color="off", delta_arrow="off")
k[5].metric("기관 보유", pct(I["heldPercentInstitutions"] * 100, sign=False) if I.get("heldPercentInstitutions") else "–")
if S.summary:
    with st.expander("사업 개요 (Yahoo Finance 원문)"):
        st.write(S.summary)

tabs = st.tabs(["주가·기술적", "재무", "성장률", "밸류에이션", "금리·매크로", "전망"])

# ================= 1. 주가·기술적 =================
with tabs[0]:
    cc = st.columns([2, 3])
    rng = cc[0].radio("기간", ["3개월", "6개월", "1년", "3년"], index=2, horizontal=True)
    over = cc[1].multiselect("표시", ["20일선", "60일선", "120일선", "볼린저밴드", "회귀 추세선", "지수 비교"],
                             default=["20일선", "60일선", "120일선", "회귀 추세선"])
    n = {"3개월": 63, "6개월": 126, "1년": 252, "3년": len(c)}[rng]
    win = px.tail(n)
    cw = win["Close"]
    tr = ind.linear_trend(cw)
    fig = make_subplots(rows=2, cols=1, shared_xaxes=True, row_heights=[.82, .18], vertical_spacing=.02)
    if "볼린저밴드" in over:
        bb = ind.bollinger(c).tail(n)
        fig.add_trace(go.Scatter(x=bb.index, y=bb["upper"], line=dict(width=0), showlegend=False, hoverinfo="skip"), 1, 1)
        fig.add_trace(go.Scatter(x=bb.index, y=bb["lower"], fill="tonexty", fillcolor="rgba(29,43,216,.10)", line=dict(width=0), name="볼린저밴드", hoverinfo="skip"), 1, 1)
    for p in (120, 60, 20):
        if f"{p}일선" in over:
            fig.add_trace(go.Scatter(x=win.index, y=ind.sma(c, p).tail(n), name=f"{p}일선", line=dict(color=MA_COL[p], width=1.4)), 1, 1)
    if "회귀 추세선" in over:
        fig.add_trace(go.Scatter(x=win.index, y=tr.line, name="회귀 추세선", line=dict(color=INK, width=1.4, dash="dash")), 1, 1)
        for sgn in (2, -2):
            fig.add_trace(go.Scatter(x=win.index, y=tr.line + sgn * tr.sd, showlegend=False, hoverinfo="skip", line=dict(color=MUTE, width=1, dash="dot")), 1, 1)
    if "지수 비교" in over and len(S.benchmark):
        b = S.benchmark.reindex(win.index).ffill()
        fig.add_trace(go.Scatter(x=win.index, y=b / b.dropna().iloc[0] * cw.iloc[0], name=f"{S.benchmark_name} (시작점 맞춤)", line=dict(color=MUTE, width=1.5)), 1, 1)
    fig.add_trace(go.Scatter(x=win.index, y=cw, name="종가", line=dict(color=ACC, width=2.2)), 1, 1)
    fig.add_trace(go.Bar(x=win.index, y=win["Volume"], name="거래량", marker_color="rgba(75,79,88,.35)", showlegend=False), 2, 1)
    st.plotly_chart(layout(fig, 520), use_container_width=True)
    note(f"회귀 추세선은 선택 기간 종가에 직선을 맞춘 것으로 기울기는 연율 {pct(tr.annual_pct, 0)}입니다. "
         f"가는 점선은 ±2σ 채널이며, 현재가는 추세선에서 {tr.z_now:+.1f}σ 위치입니다.")

    a, b = st.columns(2)
    with a:
        st.subheader(f"기간 수익률 ({S.benchmark_name} 대비)")
        rt = M.returns_table(S)
        st.markdown(html_table(rt, lambda v, c_: pct(v), color_cols=list(rt.columns)), unsafe_allow_html=True)
    with b:
        st.subheader("위험 지표")
        m = st.columns(2)
        m[0].metric("연환산 변동성 (1년)", num(RK.vol, 1, "%"))
        m[1].metric("샤프 비율 (1년)", num(RK.sharpe, 2))
        m[0].metric("최대 낙폭 (1년)", num(RK.mdd_1y, 1, "%"))
        m[1].metric(f"베타 / 상관계수", f"{num(RK.beta, 2)} / {num(RK.corr, 2)}")
        if RK.mdd_peak is not None:
            note(f"3년 최대 낙폭 {RK.mdd_all:.1f}% ({RK.mdd_peak:%Y-%m-%d} 고점 → {RK.mdd_trough:%Y-%m-%d} 저점). "
                 f"샤프 비율은 1년 수익률에서 {'한국 10년물' if cur == 'KRW' else '미 연방기금'} 금리를 뺀 값을 변동성으로 나눈 것입니다.")

    st.subheader("오실레이터")
    a, b = st.columns(2)
    rs = rsi_s.tail(n)
    with a:
        f = go.Figure(go.Scatter(x=rs.index, y=rs, name="RSI(14)", line=dict(color=ACC, width=1.8)))
        for lv in (30, 70):
            f.add_hline(y=lv, line=dict(color=MUTE, dash="dot", width=1))
        f.update_yaxes(range=[0, 100])
        st.plotly_chart(layout(f, 220), use_container_width=True)
        msg = ("70 이상 과열 구간으로 단기 조정 가능성에 주의할 구간입니다." if r_now > 70 else
               "30 이하 과매도 구간으로 기술적 반등이 나오기 쉬운 구간입니다." if r_now < 30 else
               "50 위에서 매수세가 우위인 중립 구간입니다." if r_now > 50 else "50 아래에서 매도세가 우위인 중립 구간입니다.")
        read(f"RSI <b>{r_now:.1f}</b>. {msg}")
    with b:
        mdw = md.tail(n)
        f = go.Figure()
        f.add_trace(go.Bar(x=mdw.index, y=mdw["hist"], name="히스토그램", marker_color=[UP if v >= 0 else DN for v in mdw["hist"].fillna(0)]))
        f.add_trace(go.Scatter(x=mdw.index, y=mdw.macd, name="MACD(12,26,9)", line=dict(color=ACC, width=1.6)))
        f.add_trace(go.Scatter(x=mdw.index, y=mdw.signal, name="시그널", line=dict(color=MA_COL[20], width=1.4)))
        st.plotly_chart(layout(f, 220), use_container_width=True)
        lm = md.iloc[-1]
        cross = ind.last_cross(md["hist"])
        above = lm.macd > lm.signal
        read(f"MACD가 시그널선 <b>{'위' if above else '아래'}</b>, {'상승' if above else '하락'} 모멘텀 우세. "
             + (f"{cross[0]}거래일 전 {'골든크로스' if cross[1] else '데드크로스'}. " if cross else "최근 30거래일 내 교차 없음. ")
             + f"0선 {'위' if lm.macd > 0 else '아래'}.")
    a, b = st.columns(2)
    sto = M.stochastic(px).tail(n)
    with a:
        f = go.Figure([go.Scatter(x=sto.index, y=sto.k, name="%K(14)", line=dict(color=ACC, width=1.5)),
                       go.Scatter(x=sto.index, y=sto.d, name="%D(3)", line=dict(color=MA_COL[20], width=1.3))])
        for lv in (20, 80):
            f.add_hline(y=lv, line=dict(color=MUTE, dash="dot", width=1))
        f.update_yaxes(range=[0, 100])
        st.plotly_chart(layout(f, 220), use_container_width=True)
        k_, d_ = sto.k.iloc[-1], sto.d.iloc[-1]
        read(f"스토캐스틱 %K <b>{k_:.0f}</b>, %D {d_:.0f}. " + ("80 이상 과매수권입니다." if k_ > 80 else "20 이하 과매도권입니다." if k_ < 20 else "중립 구간입니다.")
             + (" %K가 %D 위에 있습니다." if k_ > d_ else " %K가 %D 아래에 있습니다."))
    with b:
        at = M.atr(px).tail(n)
        f = go.Figure(go.Scatter(x=at.index, y=at / win["Close"] * 100, name="ATR(14) / 주가", line=dict(color=ACC, width=1.6)))
        f.update_yaxes(ticksuffix="%")
        st.plotly_chart(layout(f, 220), use_container_width=True)
        read(f"ATR(14) <b>{price(at.iloc[-1], cur)}</b>, 주가의 {at.iloc[-1] / last * 100:.1f}%. 하루 평균 이 정도 폭으로 움직이며, 손절·목표 폭을 잡을 때 기준으로 씁니다.")

    a, b = st.columns(2)
    with a:
        st.subheader("기술적 체크리스트")
        bbl = ind.bollinger(c).iloc[-1]
        pb = (last - bbl["lower"]) / (bbl["upper"] - bbl["lower"]) * 100
        vr = px["Volume"].tail(20).mean() / px["Volume"].tail(60).mean()
        chk = pd.DataFrame({"상태": [align, f"{'위' if last > ma200 else '아래'} ({pct((last / ma200 - 1) * 100)})" if pd.notna(ma200) else "–",
                                    f"{r_now:.1f}", "상향" if above else "하향", f"{sto.k.iloc[-1]:.0f}",
                                    f"{pb:.0f}% (0=하단, 100=상단)", f"{vr:.2f}배"]},
                           index=pd.Index(["이동평균 배열", "200일선", "RSI(14)", "MACD", "스토캐스틱 %K", "볼린저밴드 위치", "거래량 (20일/60일 평균)"], name="항목"))
        st.markdown(html_table(chk), unsafe_allow_html=True)
    with b:
        st.subheader("지지·저항 후보")
        lv = pd.DataFrame([(nm, price(v, cur), pct((v / last - 1) * 100)) for nm, v in M.levels(px)], columns=["구분", "가격", "현재가 대비"]).set_index("구분")
        st.markdown(html_table(lv), unsafe_allow_html=True)
        note("피벗 포인트는 전일 고가·저가·종가로 계산합니다.")

# ================= 2. 재무 =================
with tabs[1]:
    st.subheader("연간 재무제표")
    note(f"{'원화' if cur == 'KRW' else '달러'} 기준, 회계연도 말 기준 연도 표기.")
    ft = financial_table(S)
    if ft.empty:
        st.info("재무제표 데이터가 없습니다.")
    else:
        st.dataframe(ft, use_container_width=True, height=min(36 * (len(ft) + 1) + 4, 700))

    Q = S.quarterly.tail(5)
    if not Q.empty:
        st.subheader("분기 실적")
        qt = pd.DataFrame(index=[d.strftime("%Y-%m") for d in Q.index])
        qt.index.name = "분기"
        for k_ in ["매출", "영업이익", "순이익"]:
            if k_ in Q and Q[k_].notna().any():
                qt[k_] = [money(v, cur) for v in Q[k_]]
        if "영업이익" in Q:
            qt["영업이익률"] = [pct(o / r * 100, sign=False) if r else "–" for o, r in zip(Q["영업이익"], Q["매출"])]
        qall = S.quarterly["매출"]
        qt["매출 QoQ"] = [pct((qall[d] / qall.shift(1)[d] - 1) * 100) if pd.notna(qall.shift(1)[d]) else "–" for d in Q.index]
        yo = []
        for d in Q.index:
            pr = [x for x in qall.index if abs((d - x).days - 365) < 25]
            yo.append(pct((qall[d] / qall[pr[0]] - 1) * 100) if pr else "–")
        qt["매출 YoY"] = yo
        st.markdown(html_table(qt.T.rename_axis("항목")), unsafe_allow_html=True)

    a, b = st.columns(2)
    with a:
        st.subheader("이익률 추이")
        f = go.Figure()
        for k_, nm, cl in [("매출총이익", "매출총이익률", MA_COL[60]), ("영업이익", "영업이익률", ACC), ("순이익", "순이익률", MA_COL[20])]:
            s_ = (col(A, k_) / rev * 100).dropna()
            if len(s_):
                f.add_trace(go.Scatter(x=s_.index, y=s_, name=nm, mode="lines+markers+text", text=[f"{v:.1f}%" for v in s_], textposition="top center", line=dict(color=cl, width=2)))
        f.update_yaxes(ticksuffix="%")
        st.plotly_chart(layout(f, 300).update_xaxes(type="category"), use_container_width=True)
    with b:
        st.subheader("현금흐름")
        f = go.Figure()
        for k_, cl in [("영업현금흐름", ACC), ("설비투자", MUTE), ("잉여현금흐름", MA_COL[60])]:
            s_ = col(A, k_).dropna()
            if len(s_):
                f.add_trace(go.Bar(x=s_.index, y=s_, name=k_, marker_color=cl, hovertext=[money(v, cur) for v in s_]))
        st.plotly_chart(layout(f, 300).update_layout(barmode="group").update_xaxes(type="category"), use_container_width=True)
    st.subheader("재무 건전성")
    m = st.columns(4)
    m[0].metric("부채비율", f"{debt_ratio.iloc[-1]:.0f}%" if len(debt_ratio) else "–")
    m[1].metric("순현금 (현금−차입금)", money(net_cash, cur) if net_cash is not None else "–")
    m[2].metric("유동비율", f"{I['currentRatio']:.2f}배" if I.get("currentRatio") else "–")
    roe_s = (ni / col(A, "자본총계") * 100).dropna()
    m[3].metric("ROE 추이", " → ".join(f"{v:.0f}%" for v in roe_s.tail(3)) if len(roe_s) else "–")

# ================= 3. 성장률 =================
with tabs[2]:
    ry, oy = yoy(rev), yoy(op)
    qy = quarterly_yoy(S.quarterly_revenue)
    g = st.columns(4)
    g[0].metric(f"매출 CAGR ({rev.index[0]}–{rev.index[-1]})" if len(rev) else "매출 CAGR", pct(cagr(rev)))
    g[1].metric(f"{rev.index[-1]} 매출 증가율" if len(rev) else "매출 증가율", pct(ry.iloc[-1]) if len(ry) else "–")
    g[2].metric(f"{op.index[-1]} 영업이익 증가율" if len(op) else "영업이익 증가율", pct(oy.dropna().iloc[-1]) if oy.notna().any() else "–")
    g[3].metric("최근 분기 매출 YoY", pct(qy), f"{S.quarterly_revenue.index[-1]:%Y-%m} 분기" if len(S.quarterly_revenue) else None, delta_color="off", delta_arrow="off")

    def growth_bar(s: pd.Series, title: str):
        s = s.dropna()
        f = go.Figure(go.Bar(x=s.index, y=s, marker_color=[UP if v >= 0 else DN for v in s], text=[pct(v) for v in s], textposition="outside"))
        f.update_layout(title=dict(text=title, font=dict(size=15)))
        return layout(f, 260, legend=False).update_layout(margin=dict(t=40)).update_xaxes(type="category")

    a, b, q = st.columns(3)
    a.plotly_chart(growth_bar(ry, "매출 증가율 (전년 대비)"), use_container_width=True)
    b.plotly_chart(growth_bar(oy, "영업이익 증가율 (전년 대비)"), use_container_width=True)
    qr = S.quarterly_revenue
    if len(qr):
        f = go.Figure(go.Bar(x=[d.strftime("%y-%m") for d in qr.index], y=qr, marker_color=ACC, text=[money(v, cur) for v in qr], textposition="outside"))
        f.update_layout(title=dict(text="분기 매출", font=dict(size=15)))
        q.plotly_chart(layout(f, 260, legend=False).update_layout(margin=dict(t=40)), use_container_width=True)
        if len(qr) >= 4 and len(rev):
            ttm = qr.tail(4).sum()
            q.markdown(f"<p class='note'>최근 4개 분기 합계 {money(ttm, cur)}, {rev.index[-1]} 회계연도 대비 {pct((ttm / rev.iloc[-1] - 1) * 100)}.</p>", unsafe_allow_html=True)

    gr = E.get("growth")
    if isinstance(gr, pd.DataFrame) and not gr.empty:
        st.subheader("컨센서스 EPS 성장률 전망")
        lab = {"0q": "이번 분기", "+1q": "다음 분기", "0y": "올해", "+1y": "내년", "LTG": "장기(5년 연평균)"}
        gt = pd.DataFrame({"종목": gr.get("stockTrend") * 100, f"지수": gr.get("indexTrend") * 100})
        gt.index = [lab.get(i, i) for i in gt.index]
        gt.index.name = "기간"
        st.markdown(html_table(gt, lambda v, c_: pct(v), color_cols=list(gt.columns)), unsafe_allow_html=True)
        note("전년 같은 기간 대비 EPS 증가율 컨센서스입니다. 지수 값은 Yahoo가 제공하는 비교 지수 기준입니다.")

# ================= 4. 밸류에이션 =================
with tabs[3]:
    m = st.columns(6)
    m[0].metric("PER (후행)", num(V.per))
    m[1].metric("PER (선행)", num(I.get("forwardPE")))
    m[2].metric("PBR", num(V.pbr, 2))
    m[3].metric("EV/EBITDA", num(I.get("enterpriseToEbitda")))
    m[4].metric("PEG", num(I.get("pegRatio"), 2))
    m[5].metric("이익수익률 (1/PER)", num(ey, 1, "%"))

    st.subheader("PER 밴드")
    pbd = M.per_band(S)
    if pbd:
        eps_t, mults = pbd
        f = go.Figure()
        shades = ["#c7cbd3", "#a7adb9", "#7d8492", "#a7adb9", "#c7cbd3"]
        for mlt, sh in zip(mults, shades):
            f.add_trace(go.Scatter(x=eps_t.index, y=eps_t * mlt, name=f"{mlt:g}배", line=dict(color=sh, width=1.3, dash="dot")))
        f.add_trace(go.Scatter(x=c.index, y=c, name="주가", line=dict(color=ACC, width=2.2)))
        st.plotly_chart(layout(f, 380), use_container_width=True)
        note("EPS는 연간 순이익(결산 3개월 뒤 적용)과 최근 4개 분기 합산 순이익(분기말 45일 뒤 적용)을 현재 주식 수로 나눈 값입니다. 배수는 최근 1년 PER 중앙값의 60·80·100·120·140%입니다.")
    else:
        st.info("PER 밴드를 그릴 데이터가 부족합니다.")

    st.subheader("시나리오별 적정 주가 (12개월)")
    sc, sc_note = M.scenarios(S)
    if sc:
        a, b = st.columns([3, 2])
        tbl = pd.DataFrame([(s_.name, price(s_.eps, cur), f"{s_.per:.1f}배", price(s_.price, cur), pct(s_.upside)) for s_ in sc],
                           columns=["시나리오", "내년 EPS", "적용 PER", "적정 주가", "현재가 대비"]).set_index("시나리오")
        a.markdown(html_table(tbl), unsafe_allow_html=True)
        f = go.Figure(go.Bar(y=[s_.name for s_ in sc][::-1], x=[s_.price for s_ in sc][::-1], orientation="h",
                             marker_color=[DN, ACC, UP][::-1], text=[price(s_.price, cur) for s_ in sc][::-1], textposition="auto"))
        f.add_vline(x=last, line=dict(color=INK, width=2), annotation_text="현재가", annotation_position="top")
        b.plotly_chart(layout(f, 240, legend=False).update_layout(hovermode=False, margin=dict(t=36)), use_container_width=True)
        note(sc_note)
    else:
        st.info(sc_note)

# ================= 5. 금리·매크로 =================
with tabs[4]:
    m = st.columns(5)
    m[0].metric("미국 10년물", f"{us10.iloc[-1]:.2f}%", f"3개월 {d3 * 100:+.0f}bp", delta_color="off", delta_arrow="off")
    m[1].metric("미국 2년물", f"{us2.iloc[-1]:.2f}%", f"장단기차 {(us10.iloc[-1] - us2.iloc[-1]) * 100:+.0f}bp", delta_color="off", delta_arrow="off")
    m[2].metric("미 연방기금 실효금리", f"{ff.iloc[-1]:.2f}%")
    m[3].metric("한국은행 기준금리", f"{BOK_BASE_RATE['rate']:.2f}%", BOK_BASE_RATE["note"], delta_color="off", delta_arrow="off")
    m[4].metric("한국 10년물", f"{kr10.iloc[-1]:.2f}%", f"{kr10.index[-1]:%Y-%m} 월평균", delta_color="off", delta_arrow="off")
    since = pd.Timestamp.today() - pd.DateOffset(years=3)
    f = go.Figure()
    for s_, nm, cl, w in [(ff, "미 기준금리", MA_COL[60], 1.4), (us2, "미 2년", MA_COL[20], 1.4), (us10, "미 10년", ACC, 2), (kr10, "한 10년", MA_COL[120], 2)]:
        s_ = s_[s_.index >= since]
        f.add_trace(go.Scatter(x=s_.index, y=s_, name=nm, line=dict(color=cl, width=w, shape="hv" if nm == "한 10년" else "linear")))
    f.update_yaxes(ticksuffix="%")
    st.plotly_chart(layout(f, 320), use_container_width=True)
    if ey is not None:
        erp = ey - ref10
        txt = (f"이익수익률(1/PER) <b>{ey:.1f}%</b>는 {'한국' if cur == 'KRW' else '미국'} 10년물({ref10:.2f}%)보다 "
               f"<b>{abs(erp):.1f}%p {'높습니다' if erp >= 0 else '낮습니다'}</b>. "
               + ("채권 대비 주식의 기대수익 여유가 작아 금리가 오르면 밸류에이션 부담이 커지는 구조입니다. " if erp < 0 else "채권 대비 주식의 기대수익 여유가 있는 편입니다. "))
    else:
        txt = "적자이거나 PER 데이터가 없어 이익수익률 비교를 생략합니다. "
    txt += (f"미국 10년물은 3개월 동안 {abs(d3) * 100:.0f}bp {'올랐습니다' if d3 >= 0 else '내렸습니다'}. "
            + ("금리 상승기에는 PER이 높은 성장주의 할인율 부담이 커집니다." if d3 > .15 else
               "금리 하락은 성장주 밸류에이션에 우호적입니다." if d3 < -.15 else "금리는 3개월 기준 뚜렷한 방향 없이 움직이고 있습니다."))
    read(txt)

    st.subheader("금리 민감도")
    rsn = M.rate_sensitivity(S, us10)
    if rsn.beta_10bp is not None:
        m = st.columns(3)
        m[0].metric("미 10년물 10bp 상승 시", f"{rsn.beta_10bp:+.2f}%", "주간 수익률 회귀계수", delta_color="off", delta_arrow="off")
        m[1].metric("상관계수", f"{rsn.corr:+.2f}")
        m[2].metric("관측 기간", f"{rsn.n}주")
        strength = "거의 없습니다" if abs(rsn.corr) < .15 else "약합니다" if abs(rsn.corr) < .35 else "뚜렷합니다"
        read(f"최근 2년 주간 데이터로 보면, 미 10년물이 10bp 오른 주에 이 종목은 평균 {rsn.beta_10bp:+.2f}% 움직였고 "
             f"상관관계는 {strength}. " + ("금리 상승과 같은 방향으로 움직이는 경향이 있습니다." if rsn.corr > .15 else
                                       "금리 상승에 약한 경향이 있습니다." if rsn.corr < -.15 else "주가가 금리보다 다른 요인에 더 크게 좌우됩니다."))

# ================= 6. 전망 =================
with tabs[5]:
    a, b = st.columns(2)
    REC = {"strong_buy": "강력 매수", "buy": "매수", "hold": "보유", "underperform": "비중 축소", "sell": "매도"}
    with a:
        st.subheader("애널리스트 목표가")
        if tgt:
            x1, x2, x3 = st.columns(3)
            x1.metric("평균 목표가", price(tgt, cur), f"현재가 대비 {pct(upside)}", delta_color="off", delta_arrow="off")
            nop = I.get("numberOfAnalystOpinions")
            x2.metric("투자의견", REC.get(I.get("recommendationKey"), I.get("recommendationKey") or "–"),
                      f"{nop:.0f}명 · 평균 {I['recommendationMean']:.2f}" if nop and I.get("recommendationMean") else None, delta_color="off", delta_arrow="off")
            x3.metric("다음 실적 발표", nxt.strftime("%Y-%m-%d") if isinstance(nxt, dt.date) else "–")
            lo, hi = I.get("targetLowPrice"), I.get("targetHighPrice")
            f = go.Figure()
            if lo and hi:
                f.add_trace(go.Scatter(x=[lo, hi], y=[0, 0], mode="lines+markers+text", line=dict(color=ACC, width=10), opacity=.35,
                                       text=[f"최저 {price(lo, cur)}", f"최고 {price(hi, cur)}"], textposition=["bottom right", "bottom left"], hoverinfo="skip"))
            f.add_trace(go.Scatter(x=[tgt], y=[0], mode="markers+text", marker=dict(color=ACC, size=18, symbol="line-ns-open", line=dict(width=3)), text=["평균"], textposition="top center"))
            f.add_trace(go.Scatter(x=[last], y=[0], mode="markers+text", marker=dict(color=INK, size=18, symbol="line-ns-open", line=dict(width=3)), text=["현재가"], textposition="top center"))
            f.update_yaxes(visible=False, range=[-1, 1])
            st.plotly_chart(layout(f, 150, legend=False).update_layout(hovermode=False), use_container_width=True)
        else:
            st.info("목표가 데이터가 없습니다.")
    with b:
        st.subheader("투자의견 분포 추이")
        rc = S.recommendations
        if not rc.empty and "period" in rc:
            lab = {"0m": "이번 달", "-1m": "1개월 전", "-2m": "2개월 전", "-3m": "3개월 전"}
            rc = rc.iloc[::-1]
            f = go.Figure()
            for k_, nm, cl in [("strongBuy", "강력 매수", "#8f1d1a"), ("buy", "매수", UP), ("hold", "보유", "#9aa0aa"), ("sell", "매도", DN), ("strongSell", "강력 매도", "#0b3d7a")]:
                f.add_trace(go.Bar(y=[lab.get(p, p) for p in rc.period], x=rc[k_], name=nm, orientation="h", marker_color=cl, text=rc[k_], textposition="inside"))
            st.plotly_chart(layout(f, 230).update_layout(barmode="stack", hovermode="y unified"), use_container_width=True)
        else:
            st.info("투자의견 분포 데이터가 없습니다.")

    st.subheader("실적 추정치 (컨센서스)")
    lab = {"0q": "이번 분기", "+1q": "다음 분기", "0y": "올해", "+1y": "내년"}
    a, b = st.columns(2)
    for box, key, title, fmtv in [(a, "earnings", "EPS", lambda v: price(v, cur)), (b, "revenue", "매출", lambda v: money(v, cur))]:
        df = E.get(key)
        with box:
            st.markdown(f"**{title}**")
            if isinstance(df, pd.DataFrame) and not df.empty:
                t_ = pd.DataFrame({"평균": [fmtv(v) for v in df["avg"]], "최저": [fmtv(v) for v in df["low"]], "최고": [fmtv(v) for v in df["high"]],
                                   "애널리스트": [f"{v:.0f}" if pd.notna(v) else "–" for v in df["numberOfAnalysts"]],
                                   "성장률": [pct(v * 100) if pd.notna(v) else "–" for v in df["growth"]]},
                                  index=pd.Index([lab.get(i, i) for i in df.index], name="기간"))
                st.markdown(html_table(t_), unsafe_allow_html=True)
            else:
                st.info("추정치 데이터가 없습니다.")
    et = E.get("eps_trend")
    if isinstance(et, pd.DataFrame) and not et.empty:
        st.markdown("**EPS 추정치 변화** (현재 추정치가 과거 시점보다 얼마나 바뀌었는지)")
        rv = pd.DataFrame({f"{d} 대비": (et["current"] / et[c_] - 1) * 100 for d, c_ in [("7일 전", "7daysAgo"), ("30일 전", "30daysAgo"), ("90일 전", "90daysAgo")] if c_ in et},
                          index=et.index)
        rv.index = pd.Index([lab.get(i, i) for i in rv.index], name="기간")
        st.markdown(html_table(rv, lambda v, c_: pct(v), color_cols=list(rv.columns)), unsafe_allow_html=True)
        note("추정치가 오르는 종목은 시장 기대가 개선되는 중이라는 뜻으로, 주가 모멘텀과 함께 자주 보는 지표입니다.")

    if not S.target_changes.empty:
        st.subheader("최근 증권사 의견 변경")
        ud = S.target_changes.copy()
        ACT = {"up": "상향", "down": "하향", "main": "유지", "init": "신규", "reit": "재개"}
        tp = lambda v: price(v, cur) if v and pd.notna(v) and v > 0 else "–"
        pri = ud["priorPriceTarget"].tolist() if "priorPriceTarget" in ud else [None] * len(ud)
        cu = ud["currentPriceTarget"].tolist() if "currentPriceTarget" in ud else [None] * len(ud)
        t_ = pd.DataFrame({"증권사": ud["Firm"].tolist(), "의견": [f"{fr} → {to}" if fr and fr != to else to for fr, to in zip(ud["FromGrade"], ud["ToGrade"])],
                           "구분": [ACT.get(x, x) for x in ud["Action"]],
                           "목표가": [f"{tp(p_)} → {tp(c_)}" if tp(p_) != "–" and p_ != c_ else tp(c_) for p_, c_ in zip(pri, cu)]},
                          index=pd.Index([d.strftime("%Y-%m-%d") for d in ud.index], name="날짜"))
        st.markdown(html_table(t_.head(10)), unsafe_allow_html=True)

    st.subheader("신호 점수판")
    sig = signals(S, R, V)
    LAB = {1: ("긍정", UP), 0: ("중립", MUTE), -1: ("부정", DN)}
    rows = "".join(f"<tr><td><b>{s_.name}</b></td><td style='color:{LAB[s_.score][1]};font-weight:600;text-align:left'>{LAB[s_.score][0]}</td>"
                   f"<td style='text-align:left'>{s_.text}</td></tr>" for s_ in sig)
    st.markdown(f"<table class='t'>{rows}</table>", unsafe_allow_html=True)
    tot = sum(s_.score for s_ in sig)
    st.markdown(f"#### 종합: {'긍정 신호 우위' if tot >= 2 else '부정 신호 우위' if tot <= -2 else '신호 혼재'} ({tot:+d}/5)")
    note("추세·모멘텀·밸류에이션·성장·금리를 각각 +1, 0, −1로 매긴 규칙 기반 요약이며 투자 권유가 아닙니다.")

st.divider()
note("데이터: Yahoo Finance(주가·재무·컨센서스·증권사 의견, yfinance), FRED(미국 금리, 한국 10년물). "
     f"한국은행 기준금리는 {BOK_BASE_RATE['date']} 결정 기준. 주가는 수정주가이며 데이터는 1시간 캐시됩니다.")
