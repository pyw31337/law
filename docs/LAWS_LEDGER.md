# 역대 법안·특별법 원장 (Phase 1)

## 무엇을 만드나
- `data/laws_ledger.db.gz` — 제10~22대 의안 원장(제목·발의자·소관위·발의일·처리결과·공포일/공포번호·정부·부처·장관·상태·특별법/부동산 태그·법령 시행일/요약/벌칙)
- `data/laws_ledger_summary.json` — 화면·상호 서비스용 요약(대수·정부·부처·분야별 건수)
- `data/cross_real_estate_laws.json` — **렛츠에셋**이 소비하는 부동산 원장(법안별 타임라인·처벌·정부)
- `data/new_laws_alerts.json` — **렛츠로·렛츠에셋** 상단 배너용 최근 120일 입법·가결·공포 피드
- `data/law_case_keywords.json` — **렛츠뉴스**가 처벌 사례·사건 기사를 매칭할 법안별 키워드·벌칙 인덱스
- `data/statute_digests.json` — 국가법령정보센터 공개 화면에서 읽은 법령별 시행일·제정·개정이유·부칙(계도·경과조치)·벌칙
- `bills.html` — 역대 법안 원장 화면(필터·타임라인 상세)

## 수집 명령
```bash
python3 scripts/collect_laws_ledger.py list  --ages 10-22 --budget 240 --workers 48
python3 scripts/collect_laws_ledger.py prom   --budget 240 --workers 48
python3 scripts/collect_laws_ledger.py enrich
python3 scripts/collect_statute_digests.py --limit 1200 --workers 10 --budget 600
python3 scripts/collect_laws_ledger.py join
python3 scripts/collect_laws_ledger.py export
gzip -9 -c data/laws_ledger.db > data/laws_ledger.db.gz && rm data/laws_ledger.db
```

## API 실측 (2026-12-17)
| 서비스 | 용도 | 키 없이 | 비고 |
|---|---|---|---|
| `open.assembly.go.kr/portal/openapi/TVBPMBILL11` | 의안 통합검색(대수 필수) | 5건/호출, **pIndex 무시** | 그래서 의안번호를 1씩 올려 전수 조회 |
| `.../ALLBILL?BILL_NO=` | 의안 통합정보 | 1건/호출 | 공포일(PROM_DT)·공포번호·정부이송일 |
| `.../BILLINFODETAIL?BILL_ID=` | 의안 상세 | 1건/호출 | 위와 동일한 공포 정보 |
| `law.go.kr/법령/<법령명>` | 법령 머리글 | 가능 | `[시행 YYYY. M. D.] [법률 제N호, ...]` + lsiSeq |
| `law.go.kr/LSW/lsRvsDocInfoR.do?lsiSeq=` | 제정·개정문 | 가능 | 【제정·개정이유】 + 부칙(시행·경과조치) |
| `law.go.kr/DRF/lawSearch.do?OC=…` | 국가법령정보 Open API | **불가** | OC 인증 미등록 → `필수입력요소 검증 실패`(한국 IP에서도 동일) |

법제처 OPEN API 는 인증키(OC)가 등록돼 있어야 열린다. 이 저장소의 워크플로는 `LAW_OC` 시크릿을 쓰지만,
새 스크립트는 인증키 없이도 열리는 **공개 화면**(법령 머리글·제정·개정문)에서 같은 정보를 읽는다.

## 일일 증분
`.github/workflows/laws-ledger.yml` 은 GitHub App 의 `workflows` 권한이 없어 커밋할 수 없어
`docs/workflow-laws-ledger.yml` 로 두었다. 권한이 생기면 그대로 `.github/workflows/` 로 옮기면 된다.
그 전에는 맥(iMac, 한국 IP)에서 아래를 돌린다 — `scripts/run_ledger_daily.sh`.
