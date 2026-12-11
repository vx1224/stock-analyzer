# 종목 분석 리포트

종목명, 티커, 6자리 종목코드 중 하나를 입력하면 한 페이지짜리 분석 리포트를 만들어 주는 Streamlit 앱입니다.
한국(KOSPI·KOSDAQ)과 미국 종목을 실시간으로 조회합니다.

![screenshot](docs/screenshot.png)

## 리포트 구성

| 섹션 | 내용 |
|---|---|
| 요약 | 현재가, 등락률, 한 줄 진단, 시가총액·PER·PBR·ROE·배당수익률·52주 고점 |
| 주가 차트 | 20/60/120일 이동평균, 볼린저밴드, 선형회귀 추세선과 ±2σ 채널, 거래량 |
| 기술적 지표 | RSI(14), MACD(12,26,9)와 골든·데드크로스 탐지, 해석 문장 |
| 재무제표 | 최근 4개 연도 매출·이익·이익률·자산·부채·부채비율·현금흐름 |
| 성장률 | 매출 CAGR, 연도별 매출·영업이익 증가율, 최근 분기 매출과 YoY, 최근 4분기 합계 |
| 금리 환경 | 미 10년·2년·연방기금 금리, 한국은행 기준금리, 한국 10년물, 이익수익률과 국채금리 비교 |
| 전망 | 애널리스트 목표가 범위와 투자의견, 추세·모멘텀·밸류에이션·성장·금리 5개 항목 신호 점수판 |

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
tests/                 지표·성장률 계산 단위 테스트
```

## 한계

- 한글 종목명 검색은 `KR_NAMES`에 등록된 대표 종목만 됩니다. 나머지는 6자리 코드로 입력하세요.
- Yahoo Finance의 한국 종목 재무·컨센서스 값은 누락되거나 실제와 다를 수 있습니다. PER·PBR이 비어 있으면 시가총액과 재무제표로 직접 계산합니다.

## 배포 (무료)

GitHub에 올린 뒤 [Streamlit Community Cloud](https://share.streamlit.io)에서 저장소와 `app.py`를 고르면 공개 URL이 생깁니다.
