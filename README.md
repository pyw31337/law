# ⚖️ 렛츠로 (Let's Law)

> 22대 국회 생활법안, 법제처 최신 판례·법령해석, 대법원 양형위원회 형량범위 계산기, 계약서 위험 문구 점검을 **출처와 함께** 제공하는 무료 생활법률 서비스입니다.
> 서비스 주소: https://pyw31337.github.io/law/

## 📊 데이터 범위 (수치는 `data/observability/latest.json`에서 자동 집계)
| 구분 | 내용 | 원천 |
|---|---|---|
| 법제처 아카이브 색인 | 판례·헌재 결정례·법령해석·행정심판 총계 (원문은 법제처 링크) | law.go.kr (pyw31337/news:legal 동기화) |
| 화면 내 검색 색인 | 최신 판례 120 · 헌재 60 · 법령해석 80 · 국회 의안 · 편집 요약 | `data/search_index.json` |
| 국회 의안 | 22대 국회 발의 의안 (생활 키워드 중심) | open.assembly.go.kr |
| 양형기준 | 일반사기·조직적 사기·횡령·배임·뇌물수수·뇌물공여 형량범위와 특별양형인자 | 대법원 양형위원회 (`data/sentencing_guidelines.json`) |
| 계약서 점검 규칙 | 근로·임대차·용역·약관 위험 문구 13개 | 편집 규칙 (`data/contract_clause_rules.json`) |
| 편집 요약 | 생활법률 판례 요약 6건 (사건번호 원문 대조 전) · 대응 로드맵 3건 | `data/curated_guides.json` |

국제법·SCOTUS·EU 데이터는 현재 수집하지 않습니다.

## 🔄 일일 파이프라인 (`.github/workflows/daily_ingest.yml`, 매일 04:00 KST)
1. `scripts/collect_korean_law_live.py` — 국회 의안 + 법제처 아카이브 동기화 (API 장애 시 직전 의안 유지)
2. `scripts/build_search_index.py` — `law_taxonomy.py`(RULE #77 분류)로 재분류, 검색 색인 생성
3. `scripts/build_integrated_legal_analytics.py`, `scripts/record_observability.py` — 분석·관측 기록

수집 단계가 실패하면 워크플로가 실패로 남습니다(실패를 숨기지 않음).

## 🔗 URN
- 판례: `urn:law:prec:{법제처 판례일련번호}` · 헌재: `urn:law:detc:{일련번호}`
- 편집 요약: `urn:law:curated:{id}`
- 공유 링크: `https://pyw31337.github.io/law/#item={id}` · 검색: `#q={검색어}`

## ⚠️ 면책
렛츠로는 법률 자문을 제공하지 않습니다. 구체적인 사건은 대한법률구조공단(☎ 132) 또는 변호사와 상담하세요.
