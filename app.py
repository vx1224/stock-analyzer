"""종목 분석 리포트 (Streamlit).

종목명·티커·6자리 코드를 입력하면 주가 추세, 기술적 지표, 재무제표, 성장률,
금리 환경, 전망을 한 페이지에 보여준다.  실행: streamlit run app.py
"""
from __future__ import annotations

import pandas as pd
import plotly.graph_objects as go
import streamlit as st
from plotly.subplots import make_subplots

from analyzer import indicators as ind
from analyzer.analysis import (cagr, financial_table, money, pct, price, quarterly_yoy, signals, valuation, yoy)
from analyzer.data import BOK_BASE_RATE, KR_NAMES, load_rates, load_stock, resolve

st.set_page_config(page_title="종목 분석 리포트", page_icon="📈", layout="wide")

ACC, UP, DN, INK, MUTE, GRID = "#1d2bd8", "#c62a26", "#1260bd", "#111214", "#4b4f58", "#e3e5e9"
MA_COL = {20: "#d98200", 60: "#12936d", 120: "#9a3fd1"}

st.markdown("""
<style>
html, body, [class*="css"] { font-size: 16px; }
h1 { font-size: 2.6rem !important; line-height: 1.1 !important; }
.finding { font-size: 1.3rem; line-height: 1.45; margin: .3rem 0 1rem; max-width: 62ch; }
.note { color: #4b4f58; font-size: .92rem; }
.read { background: #eef0f3; border-radius: 8px; padding: .75rem 1rem; margin-top: .4rem; }
.up { color: #c62a26; } .dn { color: #1260bd; }
[data-testid="stMetricValue"] { font-size: 1.5rem; }
[data-testid="stMetricLabel"] p { color: #4b4f58; }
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


def layout(fig: go.Figure, h: int) -> go.Figure:
    fig.update_layout(height=h, margin=dict(l=8, r=8, t=8, b=8), plot_bgcolor="white", paper_bgcolor="white",
                      font=dict(color=INK, size=13), hovermode="x unified", showlegend=True,
                      legend=dict(orientation="h", y=1.02, x=0, yanchor="bottom", font=dict(size=13)))
    fig.update_xaxes(gridcolor=GRID, linecolor=GRID, tickfont=dict(color=MUTE))
    fig.update_yaxes(gridcolor=GRID, linecolor=GRID, tickfont=dict(color=MUTE), side="right")
    return fig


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

I, cur, px = S.info, S.currency, S.prices
c = px["Close"]
last, prev = c.iloc[-1], c.iloc[-2]
V = valuation(S)
tr1 = ind.linear_trend(c.tail(252))
r_now = ind.rsi(c).iloc[-1]
tgt = I.get("targetMeanPrice")
upside = (tgt / last - 1) * 100 if tgt else None
krname = next((k for k, v in KR_NAMES.items() if v == sym), None)

# ---------------- 요약 ----------------
st.caption(f"{sym} · {S.name} · {I.get('sector') or ''} {('· ' + I['industry']) if I.get('industry') else ''}")
st.title(krname or S.name)
chg = (last / prev - 1) * 100
st.markdown(f"<span style='font-size:2rem;font-weight:600'>{price(last, cur)}</span> "
            f"<span class='{'up' if chg > 0 else 'dn'}' style='font-size:1.2rem'>{'▲' if chg > 0 else '▼'} {pct(chg, 2)}</span> "
            f"<span class='note'>{c.index[-1]:%Y-%m-%d} 종가</span>", unsafe_allow_html=True)
trend_word = "상승" if tr1.annual_pct > 8 else "하락" if tr1.annual_pct < -8 else "횡보"
rsi_word = "과열권" if r_now > 70 else "과매도권" if r_now < 30 else "중립권"
finding = f"1년 회귀 추세는 {trend_word}(연 {pct(tr1.annual_pct, 0)})이고, RSI는 {rsi_word}입니다."
if upside is not None:
    finding += f" 애널리스트 평균 목표가는 현재가보다 {abs(upside):.0f}% {'높습니다' if upside >= 0 else '낮습니다'}."
st.markdown(f"<p class='finding'>{finding}</p>", unsafe_allow_html=True)

hi52 = I.get("fiftyTwoWeekHigh") or c.tail(252).max()
lo52 = I.get("fiftyTwoWeekLow") or c.tail(252).min()
k = st.columns(6)
k[0].metric("시가총액", money(I.get("marketCap"), cur))
k[1].metric("PER", f"{V.per:.1f}" if V.per else "–", f"선행 {I['forwardPE']:.1f}" if I.get("forwardPE") else None, delta_color="off", delta_arrow="off")
k[2].metric("PBR", f"{V.pbr:.2f}" if V.pbr else "–")
k[3].metric("ROE", pct(V.roe, sign=False))
k[4].metric("배당수익률", f"{I['dividendYield']:.2f}%" if I.get("dividendYield") is not None else "–")
k[5].metric("52주 고점", price(hi52, cur), f"고점 대비 {pct((last / hi52 - 1) * 100)} · 저점 {price(lo52, cur)}", delta_color="off", delta_arrow="off")

# ---------------- 주가 차트 ----------------
st.divider()
cc = st.columns([2, 3])
rng = cc[0].radio("기간", ["3개월", "6개월", "1년", "3년"], index=2, horizontal=True)
over = cc[1].multiselect("표시", ["20일선", "60일선", "120일선", "볼린저밴드", "회귀 추세선"],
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
fig.add_trace(go.Scatter(x=win.index, y=cw, name="종가", line=dict(color=ACC, width=2.2)), 1, 1)
fig.add_trace(go.Bar(x=win.index, y=win["Volume"], name="거래량", marker_color="rgba(75,79,88,.35)", showlegend=False), 2, 1)
st.plotly_chart(layout(fig, 520), use_container_width=True)
st.markdown(f"<p class='note'>회귀 추세선은 선택 기간 종가에 직선을 맞춘 것으로 기울기는 연율 {pct(tr.annual_pct, 0)}입니다. "
            f"가는 점선은 ±2σ 채널이며, 현재가는 추세선에서 {tr.z_now:+.1f}σ 위치입니다.</p>", unsafe_allow_html=True)

# ---------------- 기술적 지표 ----------------
st.header("기술적 지표")
a, b = st.columns(2)
rs = ind.rsi(c).tail(n)
with a:
    st.subheader("RSI (14일)")
    f = go.Figure(go.Scatter(x=rs.index, y=rs, name="RSI", line=dict(color=ACC, width=1.8)))
    for lv in (30, 70):
        f.add_hline(y=lv, line=dict(color=MUTE, dash="dot", width=1))
    f.update_yaxes(range=[0, 100])
    st.plotly_chart(layout(f, 240), use_container_width=True)
    msg = ("70 이상 과열 구간으로 단기 조정 가능성에 주의할 구간입니다." if r_now > 70 else
           "30 이하 과매도 구간으로 기술적 반등이 나오기 쉬운 구간입니다." if r_now < 30 else
           "50 위에서 매수세가 우위인 중립 구간입니다." if r_now > 50 else "50 아래에서 매도세가 우위인 중립 구간입니다.")
    st.markdown(f"<div class='read'>현재 RSI <b>{r_now:.1f}</b>. {msg}</div>", unsafe_allow_html=True)
md = ind.macd(c)
mdw = md.tail(n)
with b:
    st.subheader("MACD (12, 26, 9)")
    f = go.Figure()
    f.add_trace(go.Bar(x=mdw.index, y=mdw["hist"], name="히스토그램", marker_color=[UP if v >= 0 else DN for v in mdw["hist"].fillna(0)]))
    f.add_trace(go.Scatter(x=mdw.index, y=mdw.macd, name="MACD", line=dict(color=ACC, width=1.6)))
    f.add_trace(go.Scatter(x=mdw.index, y=mdw.signal, name="시그널", line=dict(color=MA_COL[20], width=1.4)))
    st.plotly_chart(layout(f, 240), use_container_width=True)
    lm = md.iloc[-1]
    cross = ind.last_cross(md["hist"])
    above = lm.macd > lm.signal
    txt = (f"MACD가 시그널선 <b>{'위' if above else '아래'}</b>에 있어 {'상승' if above else '하락'} 모멘텀이 우세합니다. "
           + (f"{cross[0]}거래일 전 {'골든크로스' if cross[1] else '데드크로스'}가 나왔습니다. " if cross else "최근 30거래일 내 교차는 없습니다. ")
           + f"0선 {'위' if lm.macd > 0 else '아래'}에 있습니다.")
    st.markdown(f"<div class='read'>{txt}</div>", unsafe_allow_html=True)

# ---------------- 재무제표 ----------------
st.header("재무제표 요약")
st.markdown(f"<p class='note'>연간, {'원화' if cur == 'KRW' else '달러'} 기준. 회계연도 말 기준 연도 표기.</p>", unsafe_allow_html=True)
ft = financial_table(S)
if ft.empty:
    st.info("재무제표 데이터가 없습니다.")
else:
    st.dataframe(ft, use_container_width=True, height=min(36 * (len(ft) + 1) + 4, 620))

# ---------------- 성장률 ----------------
st.header("성장률")
A = S.annual.tail(4)
rev = A["매출"] if "매출" in A else pd.Series(dtype=float)
op = A["영업이익"] if "영업이익" in A else pd.Series(dtype=float)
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
    return layout(f, 260).update_layout(showlegend=False, margin=dict(t=40))


a, b, q = st.columns(3)
a.plotly_chart(growth_bar(ry, "매출 증가율 (전년 대비)"), use_container_width=True)
b.plotly_chart(growth_bar(oy, "영업이익 증가율 (전년 대비)"), use_container_width=True)
qr = S.quarterly_revenue
if len(qr):
    f = go.Figure(go.Bar(x=[d.strftime("%y-%m") for d in qr.index], y=qr, marker_color=ACC, text=[money(v, cur) for v in qr], textposition="outside"))
    f.update_layout(title=dict(text="최근 분기 매출", font=dict(size=15)))
    q.plotly_chart(layout(f, 260).update_layout(showlegend=False, margin=dict(t=40)), use_container_width=True)
    if len(qr) >= 4 and len(rev):
        ttm = qr.tail(4).sum()
        q.markdown(f"<p class='note'>최근 4개 분기 합계 {money(ttm, cur)}, {rev.index[-1]} 회계연도 대비 {pct((ttm / rev.iloc[-1] - 1) * 100)}.</p>", unsafe_allow_html=True)

# ---------------- 금리 ----------------
st.header("금리 환경")
us10, us2, ff, kr10 = R["us10"], R["us2"], R["ff"], R["kr10"]
d3 = us10.iloc[-1] - us10[us10.index <= us10.index[-1] - pd.Timedelta(days=90)].iloc[-1]
m = st.columns(5)
m[0].metric("미국 10년물", f"{us10.iloc[-1]:.2f}%", f"3개월 {d3 * 100:+.0f}bp", delta_color="off", delta_arrow="off")
m[1].metric("미국 2년물", f"{us2.iloc[-1]:.2f}%", f"장단기차 {(us10.iloc[-1] - us2.iloc[-1]) * 100:+.0f}bp", delta_color="off", delta_arrow="off")
m[2].metric("미 연방기금 실효금리", f"{ff.iloc[-1]:.2f}%")
m[3].metric("한국은행 기준금리", f"{BOK_BASE_RATE['rate']:.2f}%", BOK_BASE_RATE["note"], delta_color="off", delta_arrow="off")
m[4].metric("한국 10년물", f"{kr10.iloc[-1]:.2f}%", f"{kr10.index[-1]:%Y-%m} 월평균", delta_color="off", delta_arrow="off")
since = pd.Timestamp.today() - pd.DateOffset(years=3)
f = go.Figure()
for s_, nm, col, w in [(ff, "미 기준금리", MA_COL[60], 1.4), (us2, "미 2년", MA_COL[20], 1.4), (us10, "미 10년", ACC, 2), (kr10, "한 10년", MA_COL[120], 2)]:
    s_ = s_[s_.index >= since]
    f.add_trace(go.Scatter(x=s_.index, y=s_, name=nm, line=dict(color=col, width=w, shape="hv" if nm == "한 10년" else "linear")))
f.update_yaxes(ticksuffix="%")
st.plotly_chart(layout(f, 300), use_container_width=True)
ref = kr10.iloc[-1] if cur == "KRW" else us10.iloc[-1]
if V.per and V.per > 0:
    ey = 100 / V.per
    erp = ey - ref
    txt = (f"이 종목의 이익수익률(1/PER)은 <b>{ey:.1f}%</b>로 {'한국' if cur == 'KRW' else '미국'} 10년물 금리({ref:.2f}%)보다 "
           f"<b>{abs(erp):.1f}%p {'높습니다' if erp >= 0 else '낮습니다'}</b>. "
           + ("채권 대비 주식의 기대수익 여유가 작아 금리가 오르면 밸류에이션 부담이 커지는 구조입니다. " if erp < 0 else "채권 대비 주식의 기대수익 여유가 있는 편입니다. "))
else:
    txt = "적자이거나 PER 데이터가 없어 이익수익률 비교를 생략합니다. "
txt += (f"미국 10년물은 3개월 동안 {abs(d3) * 100:.0f}bp {'올랐습니다' if d3 >= 0 else '내렸습니다'}. "
        + ("금리 상승기에는 PER이 높은 성장주의 할인율 부담이 커집니다." if d3 > .15 else
           "금리 하락은 성장주 밸류에이션에 우호적입니다." if d3 < -.15 else "금리는 3개월 기준 뚜렷한 방향 없이 움직이고 있습니다."))
st.markdown(f"<div class='read'>{txt}</div>", unsafe_allow_html=True)

# ---------------- 전망 ----------------
st.header("전망")
a, b = st.columns(2)
with a:
    st.subheader("애널리스트 컨센서스")
    REC = {"strong_buy": "강력 매수", "buy": "매수", "hold": "보유", "underperform": "비중 축소", "sell": "매도"}
    if tgt:
        x1, x2 = st.columns(2)
        x1.metric("평균 목표가", price(tgt, cur), f"현재가 대비 {pct(upside)}")
        nop = I.get("numberOfAnalystOpinions")
        x2.metric("투자의견", REC.get(I.get("recommendationKey"), I.get("recommendationKey") or "–"),
                  f"{nop:.0f}명 · 평균 {I['recommendationMean']:.2f} (1=강력매수)" if nop and I.get("recommendationMean") else None, delta_color="off", delta_arrow="off")
        lo, hi = I.get("targetLowPrice"), I.get("targetHighPrice")
        f = go.Figure()
        if lo and hi:
            f.add_trace(go.Scatter(x=[lo, hi], y=[0, 0], mode="lines+markers+text", line=dict(color=ACC, width=10), opacity=.35,
                                   text=[f"최저 {price(lo, cur)}", f"최고 {price(hi, cur)}"], textposition="bottom center", hoverinfo="skip"))
        f.add_trace(go.Scatter(x=[tgt], y=[0], mode="markers+text", marker=dict(color=ACC, size=16, symbol="line-ns-open", line=dict(width=3)), text=["평균"], textposition="top center"))
        f.add_trace(go.Scatter(x=[last], y=[0], mode="markers+text", marker=dict(color=INK, size=16, symbol="line-ns-open", line=dict(width=3)), text=["현재가"], textposition="top center"))
        f.update_yaxes(visible=False, range=[-1, 1])
        st.plotly_chart(layout(f, 150).update_layout(showlegend=False, hovermode=False), use_container_width=True)
        extra = []
        if I.get("forwardEps"):
            extra.append(f"선행 EPS {price(I['forwardEps'], cur)}")
        if I.get("forwardPE"):
            extra.append(f"선행 PER {I['forwardPE']:.1f}배")
        if I.get("earningsGrowth") is not None:
            extra.append(f"최근 분기 이익 증가율 {pct(I['earningsGrowth'] * 100)}")
        if extra:
            st.markdown(f"<p class='note'>{' · '.join(extra)}</p>", unsafe_allow_html=True)
    else:
        st.info("컨센서스 데이터가 없습니다.")
with b:
    st.subheader("신호 점수판")
    sig = signals(S, R, V)
    LAB = {1: ("긍정", UP), 0: ("중립", MUTE), -1: ("부정", DN)}
    rows = "".join(f"<tr><td style='padding:8px 10px 8px 0'><b>{s.name}</b></td>"
                   f"<td style='padding:8px 10px;color:{LAB[s.score][1]};font-weight:600'>{LAB[s.score][0]}</td>"
                   f"<td style='padding:8px 0'>{s.text}</td></tr>" for s in sig)
    st.markdown(f"<table style='width:100%;border-collapse:collapse'>{rows}</table>", unsafe_allow_html=True)
    tot = sum(s.score for s in sig)
    st.markdown(f"#### 종합: {'긍정 신호 우위' if tot >= 2 else '부정 신호 우위' if tot <= -2 else '신호 혼재'} ({tot:+d}/5)")
    st.markdown("<p class='note'>추세·모멘텀·밸류에이션·성장·금리를 각각 +1, 0, −1로 매긴 규칙 기반 요약이며 투자 권유가 아닙니다.</p>", unsafe_allow_html=True)

st.divider()
st.markdown("<p class='note'>데이터: Yahoo Finance(주가·재무·컨센서스, yfinance), FRED(미국 금리, 한국 10년물). "
            f"한국은행 기준금리는 {BOK_BASE_RATE['date']} 결정 기준. 주가는 수정주가이며 데이터는 1시간 캐시됩니다.</p>", unsafe_allow_html=True)
