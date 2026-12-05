# Let's Law (렛츠로) 에이전트 공통 인수인계 계약

> 이 문서는 Codex, Claude, Gemini 및 로컬 에이전트가 렛츠로 법률·판례 데이터베이스를 이어서 운영하기 위한 단일 계약서입니다.

## 1. 정본 및 저장소 원칙
- **정본 경로**: `/Users/pyw31337/Developer/law`
- **단일 진실 공급원(SSOT)**: 판례, 헌법재판소 결정례, 대법원 양형기준 데이터는 오직 이 레포지토리에서만 수정·확장한다.
- **연합 소비**: 뉴스보드 등 타 서비스는 이 레포지토리의 `data/precedents_db.json`을 온디맨드 fetch하여 표시한다.

## 2. 데이터 스키마 및 URN 규정
- **판례 URN**: `urn:law:precedent:{case_no}`
- **필수 필드**: `case_no`, `court`, `date`, `case_name`, `crime_type`, `statute`, `summary`, `factors`, `sentencing_guideline`, `verdict` (`sentence`, `key_takeaway`).
- **가중/감경 인자**: 대법원 양형위원회 기준에 따라 객관적 사실(초범, 합의, 공탁금, 피해금액, 범죄집단 여부)에 기반하여 작성하며 추정치를 배제한다.

## 3. 국회 의안 원장과 일일 동기화
- 뉴스보드의 `com.pyw31337.newsboard-pol` 수집기가 열린국회정보를 수집해 `pyw31337/news:politicians`에 발행합니다. 렛츠로는 04:00 KST에 공개 22대 의안 원장을 커밋 SHA로 고정해 읽습니다.
- 기존 의안 ID를 유지하면서 최신 100건과 생활 키워드별 최대 25건을 합칩니다. 동일 의안은 한 번만 게시합니다. 원장 오류나 직전 정상 원장 대비 1% 초과 축소 시 마지막 정상 게시본과 SHA를 보존합니다.
- `data/observability/latest.json`의 `assembly_archive_verified`는 읽어 검증한 원장 크기, `assembly_bills_retained`는 렛츠로 게시 건수입니다. 공식 원장 동기화 수치는 렛츠로의 직접 수집 건수에 더하지 않습니다.
