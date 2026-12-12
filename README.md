# 종목 분석 리포트

종목명, 티커, 6자리 종목코드 중 하나를 입력하면 한 페이지짜리 분석 리포트를 만들어 주는 Streamlit 앱입니다.
한국(KOSPI·KOSDAQ)과 미국 종목을 실시간으로 조회합니다.

![screenshot](docs/screenshot.png)

## 리포트 구성

맨 위에 현재가, 한 줄 진단, 규칙 기반 투자 포인트·리스크, 핵심 지표 12개(시가총액, PER, PBR, EV/EBITDA, ROE·ROA, 다음 실적 발표일, 영업이익률, 배당, 베타, 변동성, 52주 고점, 기관 보유)가 나오고, 아래 6개 탭으로 나뉩니다.

| 탭 | 내용 |
|---|---|
| 주가·기술적 | 이동평균·볼린저밴드·회귀 추세선(±2σ)·지수 비교 차트, 기간 수익률과 지수 대비 초과수익, 변동성·최대낙폭·샤프·베타, RSI·MACD·스토캐스틱·ATR, 기술적 체크리스트, 피벗·20/60일 고저 기반 지지·저항 |
| 재무 | 4개년 손익·재무상태·현금흐름, 최근 5분기 실적과 QoQ·YoY, 이익률 추이, 현금흐름 차트, 부채비율·순현금·유동비율·ROE 추이 |
| 성장률 | 매출 CAGR, 연도별 매출·영업이익 증가율, 분기 매출과 최근 4분기 합계, 컨센서스 EPS 성장률(종목 대 지수) |
| 밸류에이션 | 후행·선행 PER, PBR, EV/EBITDA, PEG, PER 밴드 차트, 약세·기본·강세 시나리오 적정 주가 |
| 금리·매크로 | 미 10년·2년·연방기금 금리, 한국은행 기준금리, 한국 10년물, 이익수익률과 국채금리 비교, 미 10년물 변화에 대한 주가 민감도 |
| 전망 | 목표가 범위, 투자의견 분포 추이, EPS·매출 추정치(분기·연간), 추정치 수정 추이, 최근 증권사 의견 변경, 5개 항목 신호 점수판 |

신호 점수판은 정해진 규칙으로 각 항목을 +1/0/−1로 매긴 요약이며 투자 권유가 아닙니다.

## 실행

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
streamlit run app.py
```

테스트: `pip install pytest && pytest`

## 데이터 출처

- 주가·재무제표·컨센서스: Yahoo Finance (`yfinance`), 수정주가 기준, 1시간 캐시
- 금리: FRED (DGS10, DGS2, DFF, IRLTLT01KRM156N), API 키 불필요
- 한국은행 기준금리: `analyzer/data.py`의 `BOK_BASE_RATE` (금통위 결정 때 갱신)

## 구조

```
app.py                 Streamlit 화면
analyzer/data.py       종목 검색, Yahoo·FRED 데이터 수집
analyzer/indicators.py 이동평균, RSI, MACD, 볼린저밴드, 회귀 추세선
analyzer/analysis.py   밸류에이션, 재무표, 성장률, 신호 점수판
analyzer/metrics.py    수익률·위험지표, 스토캐스틱·ATR·지지/저항, 금리 민감도, 시나리오, PER 밴드
tests/                 지표·성장률 계산 단위 테스트
```

## 한계

- 한글 종목명 검색은 `KR_NAMES`에 등록된 대표 종목만 됩니다. 나머지는 6자리 코드로 입력하세요.
- Yahoo Finance의 한국 종목 재무·컨센서스 값은 누락되거나 실제와 다를 수 있습니다. PER·PBR이 비어 있으면 시가총액과 재무제표로 직접 계산합니다.

## 배포 (무료)

GitHub에 올린 뒤 [Streamlit Community Cloud](https://share.streamlit.io)에서 저장소와 `app.py`를 고르면 공개 URL이 생깁니다.
