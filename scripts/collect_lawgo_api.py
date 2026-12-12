#!/usr/bin/env python3
"""
scripts/collect_lawgo_api.py
국가법령정보센터 OPEN API(DRF) 증분 수집 — 판례(prec)·헌재결정(detc)·법령해석(expc)·행정심판(decc)

- 목록 API(lawSearch.do)로 사건 메타데이터(사건번호·사건명·선고일자·법원)를 대량 확보한다.
- 상세 API(lawService.do)는 최근 항목만 골라 판시사항·판결요지·참조조문을 채운다(--detail).
- 상태(페이지 커서)는 data/collect_state.json 에 남겨 중단·재개가 멱등하다(RULE #76).
- 한 실행에 처리할 페이지 수를 --pages 로 제한한다. 매일 조금씩 누적하는 것이 기본값이다.

주의: law.go.kr DRF 는 등록 도메인을 Referer 로 검증한다. OC 는 등록된 이메일 아이디.
"""
from __future__ import annotations

import argparse
import html
import json
import os
import re
import sqlite3
import sys
import time
from datetime import datetime, timezone, timedelta
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import quote
from urllib.request import Request, urlopen

KST = timezone(timedelta(hours=9))
ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"

sys.path.insert(0, str(Path(__file__).resolve().parent))
import lawdb  # noqa: E402  (판례는 data/lawgo_prec.db, 나머지는 statutes_master.db)
STATE_PATH = DATA / "collect_state.json"

OC = os.environ.get("LETSLAW_OC", "pyw31337")
UA = "Mozilla/5.0 (LetsLaw legal archive; +https://pyw31337.github.io/law/)"
HEADERS = {
    "User-Agent": UA,
    "Referer": "https://pyw31337.github.io/",
    "Origin": "https://pyw31337.github.io",
}

TARGETS = {
    "prec": {"idkey": "판례일련번호", "no": "사건번호", "title": "사건명", "court": "법원명",
             "date": "선고일자", "path": "precInfoP.do?precSeq="},
    "detc": {"idkey": "헌재결정례일련번호", "no": "사건번호", "title": "사건명", "court": None,
             "date": "종국일자", "path": "detcInfoP.do?detcSeq="},
    "expc": {"idkey": "법령해석례일련번호", "no": "안건번호", "title": "안건명", "court": None,
             "date": "회신일자", "path": "expcInfoP.do?expcSeq="},
    "decc": {"idkey": "행정심판재결례일련번호", "no": "사건번호", "title": "사건명", "court": "재결청",
             "date": "의결일자", "path": "deccInfoP.do?deccSeq="},
}
DETAIL_KEYS = {
    "prec": ("판시사항", "판결요지", "참조조문", "참조판례"),
    "detc": ("판시사항", "결정요지", "결정내용", "참조조문"),
    "expc": ("질의요지", "회답", "이유"),
    "decc": ("청구취지", "재결요지", "주문", "이유"),
}


def clean(value: str, limit: int | None = None) -> str:
    if not value:
        return ""
    s = html.unescape(str(value))
    s = re.sub(r"<br\s*/?>", " ", s, flags=re.IGNORECASE)
    s = re.sub(r"<[^>]+>", " ", s)
    s = re.sub(r"[ \t\u00a0]+", " ", s)
    s = re.sub(r"\s*\n\s*", " ", s).strip()
    return s[:limit] if limit else s


# 외부 API가 느려지면 재시도가 곱해져 실행 전체가 6시간 한도에 닿는다
# (2026-12-12 daily_ingest #30 취소). 호출당 상한을 줄이고, 연속 실패가
# 쌓이면 서킷 브레이커로 그날 증분을 접는다. 커서·상태는 이미 저장돼 있어
# 다음 실행이 이어받는다.
DEADLINE = None            # time.monotonic() 기준 종료 시각 (main에서 설정)
FAIL_STREAK = 0            # 연속 fetch 실패 수
FAIL_LIMIT = 4             # 이만큼 연속 실패하면 이후 호출을 하지 않는다


def fetch_json(url: str, timeout: int = 15, attempt: int = 2):
    global FAIL_STREAK
    if FAIL_STREAK >= FAIL_LIMIT:
        return None
    if DEADLINE is not None and time.monotonic() > DEADLINE:
        return None
    last = None
    for k in range(attempt):
        try:
            with urlopen(Request(url, headers=HEADERS), timeout=timeout) as resp:
                FAIL_STREAK = 0
                return json.loads(resp.read().decode("utf-8", "replace"))
        except (HTTPError, URLError, TimeoutError, json.JSONDecodeError) as exc:
            last = exc
            if k + 1 < attempt:
                time.sleep(2)
    FAIL_STREAK += 1
    print(f"[warn] fetch failed {url.split('?')[0]}: {type(last).__name__}: {last} "
          f"(연속 실패 {FAIL_STREAK}/{FAIL_LIMIT})", file=sys.stderr)
    return None


def ensure_schema(conn: sqlite3.Connection) -> None:
    lawdb.ensure_schema(conn)


def load_state() -> dict:
    if STATE_PATH.exists():
        try:
            return json.loads(STATE_PATH.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            pass
    return {}


def save_state(state: dict) -> None:
    tmp = STATE_PATH.with_suffix('.json.tmp')
    tmp.write_text(json.dumps(state, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    tmp.replace(STATE_PATH)   # 원자적 교체 — 중간에 끊겨도 파일이 깨지지 않는다


def body_of(payload: dict, target: str) -> tuple[dict, list]:
    if not isinstance(payload, dict):
        return {}, []
    body = payload.get(target.capitalize() + "Search") or payload.get(f"{target}Search") or {}
    if not body:
        body = next((v for v in payload.values() if isinstance(v, dict)), {})
    rows = []
    for key, value in body.items():
        if isinstance(value, list):
            rows = value
        elif isinstance(value, dict) and "id" in value:
            rows = [value]
    return body, rows


UPSERT_SQL = """
INSERT INTO lawgo_decisions (id, kind, case_no, title, court, decided, summary, official_url, cat, src, detail)
VALUES (?,?,?,?,?,?, '', ?, NULL, 'api', 0)
ON CONFLICT(id) DO UPDATE SET
  case_no = excluded.case_no,
  title = excluded.title,
  court = CASE WHEN COALESCE(excluded.court,'') <> '' THEN excluded.court ELSE court END,
  decided = CASE WHEN COALESCE(excluded.decided,'') <> '' THEN excluded.decided ELSE decided END,
  official_url = excluded.official_url,
  kind = excluded.kind
"""


def upsert_rows(conn: sqlite3.Connection, target: str, rows: list, catalog_total: int) -> tuple[int, int]:
    """목록 API 응답을 한 번의 executemany 로 반영한다. 기존 요약·분류는 지우지 않는다."""
    spec = TARGETS[target]
    before = conn.execute("SELECT count(*) FROM lawgo_decisions WHERE kind=?", (target,)).fetchone()[0]
    payload = []
    for row in rows:
        seq = str(row.get(spec["idkey"]) or "").strip()
        if not seq:
            continue
        title = clean(row.get(spec["title"]) or "", 300)
        court = ""
        if target == "detc":
            court = "헌법재판소"
        elif target == "expc":
            court = "법제처"
        elif spec["court"]:
            court = clean(row.get(spec["court"]) or "", 60)
        case_no = clean(row.get(spec["no"]) or "", 80)
        decided = str(row.get(spec["date"]) or "").strip()
        if re.fullmatch(r"\d{8}", decided):
            decided = f"{decided[:4]}.{decided[4:6]}.{decided[6:]}"
        url = f"https://www.law.go.kr/LSW/{spec['path']}{seq}"
        payload.append((f"{target}:{seq}", target, case_no, title, court, decided, url))
    if payload:
        conn.executemany(UPSERT_SQL, payload)
        conn.commit()
    after = conn.execute("SELECT count(*) FROM lawgo_decisions WHERE kind=?", (target,)).fetchone()[0]
    inserted = max(0, after - before)
    return inserted, len(payload) - inserted


def enrich_details(conn: sqlite3.Connection, target: str, limit: int, state: dict) -> int:
    """최근 항목 중 상세 텍스트가 없는 것부터 판결요지·참조조문을 채운다."""
    done_key = f"detail_done_{target}"
    marks = state.setdefault(done_key, [])
    rows = conn.execute(
        "SELECT id, case_no FROM lawgo_decisions WHERE kind=? AND (detail IS NULL OR detail=0)"
        " ORDER BY decided DESC LIMIT ?", (target, limit * 4),
    ).fetchall()
    filled = 0
    misses = 0
    for ident, case_no in rows:
        if filled >= limit or misses >= 3:
            break
        if ident in marks:
            continue
        seq = ident.split(":", 1)[1]
        payload = fetch_json(f"https://www.law.go.kr/DRF/lawService.do?OC={quote(OC)}&target={target}&ID={seq}&type=JSON")
        if not payload:
            misses += 1
            continue
        misses = 0
        body = next((v for v in payload.values() if isinstance(v, dict)), {})
        if not body:
            continue
        parts = [clean(body.get(k) or "") for k in DETAIL_KEYS[target]]
        summary = next((p for p in parts if len(p) > 40), "") or (parts[0] if parts else "")
        refs = clean(body.get("참조조문") or "", 400)
        conn.execute(
            "UPDATE lawgo_decisions SET summary=?, refs=?, detail=1 WHERE id=?",
            (summary[:1200], refs, ident),
        )
        marks.append(ident)
        filled += 1
        time.sleep(0.25)
    state[done_key] = marks[-20000:]
    conn.commit()
    return filled


def classify_pending(conn: sqlite3.Connection, limit: int = 40000) -> int:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from law_taxonomy import classify  # RULE #77

    rows = conn.execute(
        "SELECT id, title, case_no, summary FROM lawgo_decisions WHERE cat IS NULL OR cat='' LIMIT ?", (limit,)
    ).fetchall()
    for ident, title, case_no, summary in rows:
        conn.execute("UPDATE lawgo_decisions SET cat=? WHERE id=?",
                     (classify(title or "", body=summary or ""), ident))
    conn.commit()
    return len(rows)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--pages", type=int, default=60, help="대상별로 이번 실행에서 읽을 목록 페이지 수")
    ap.add_argument("--detail", type=int, default=0, help="상세(판결요지)를 채울 최근 항목 수(대상별)")
    ap.add_argument("--targets", default="prec,detc,expc,decc")
    ap.add_argument("--max-total", type=int, default=400000, help="DB에 이만큼 있으면 목록 수집을 멈춘다")
    ap.add_argument("--deadline-minutes", type=float, default=35,
                    help="이 시간이 지나면 남은 대상·페이지를 접고 상태를 저장한 뒤 종료한다")
    args = ap.parse_args()
    global DEADLINE
    DEADLINE = time.monotonic() + args.deadline_minutes * 60

    now = datetime.now(KST).isoformat(timespec="seconds")
    state = load_state()
    report = {"at": now, "targets": {}}
    classified = 0
    total_rows_all = 0
    for target in [t.strip() for t in args.targets.split(",") if t.strip()]:
        if target not in TARGETS:
            continue
        with lawdb.connect(target) as conn:      # prec → lawgo_prec.db, 나머지 → statutes_master.db
            total_rows = conn.execute("SELECT count(*) FROM lawgo_decisions WHERE kind=?", (target,)).fetchone()[0]
            st = state.setdefault(f"page_{target}", {"page": 1, "catalog": 0})
            have = conn.execute("SELECT count(*) FROM lawgo_decisions WHERE kind=?", (target,)).fetchone()[0]
            added = changed = 0
            pages_read = 0
            # 하루 커서가 어디에 있든 '가장 최근 자료'는 매번 확인한다(새 자료가 늦게 들어오지 않게)
            for fresh_page in (1, 2):
                payload = fetch_json(
                    f"https://www.law.go.kr/DRF/lawSearch.do?OC={quote(OC)}&target={target}"
                    f"&type=JSON&display=100&page={fresh_page}&sort=ddes")
                if not payload:
                    break
                body, rows = body_of(payload, target)
                if body.get("totalCnt"):
                    st["catalog"] = int(str(body["totalCnt"]))
                if rows:
                    ins, upd = upsert_rows(conn, target, rows, st.get("catalog", 0))
                    added += ins
                    changed += upd
                time.sleep(0.15)
            for _ in range(args.pages):
                if total_rows + added >= args.max_total:
                    break
                page = st["page"]
                url = (f"https://www.law.go.kr/DRF/lawSearch.do?OC={quote(OC)}&target={target}"
                       f"&type=JSON&display=100&page={page}&sort=ddes")
                payload = fetch_json(url)
                if payload is None:
                    break
                body, rows = body_of(payload, target)
                catalog = int(str(body.get("totalCnt") or 0) or 0)
                if catalog:
                    st["catalog"] = catalog
                    # 카탈로그가 줄었으면(연도 정리 등) 커서를 되감는다
                    last_page = max(1, (catalog + 99) // 100)
                    if page > last_page:
                        st["page"] = 1
                        continue
                if not rows:
                    st["page"] = 1
                    break
                ins, upd = upsert_rows(conn, target, rows, st.get("catalog", 0))
                added += ins
                changed += upd
                pages_read += 1
                st["page"] = page + 1
                if st["page"] > max(1, (st.get("catalog", 0) + 99) // 100):
                    st["page"] = 1
                state["progress"] = {"target": target, "page": st["page"], "at": datetime.now(KST).isoformat(timespec="seconds")}
                save_state(state)   # 페이지마다 커서 저장 — 중간에 끊겨도 이어서
                time.sleep(0.15)
            details = enrich_details(conn, target, args.detail, state) if args.detail else 0
            have_now = conn.execute("SELECT count(*) FROM lawgo_decisions WHERE kind=?", (target,)).fetchone()[0]
            report["targets"][target] = {
                "pages": pages_read, "inserted": added, "refreshed": changed,
                "in_db": have_now, "catalog": st.get("catalog", 0), "details": details,
            }
            total_rows = conn.execute("SELECT count(*) FROM lawgo_decisions WHERE kind=?", (target,)).fetchone()[0]
            print(f"[{target}] +{added} (db {have_now:,} / catalog {st.get('catalog', 0):,}) pages={pages_read}")
            classified += classify_pending(conn)
            total_rows_all += total_rows
    report["classified"] = classified
    if FAIL_STREAK >= FAIL_LIMIT:
        report["stopped"] = "circuit_breaker"
    elif DEADLINE is not None and time.monotonic() > DEADLINE:
        report["stopped"] = "deadline"
    report["total_rows"] = total_rows_all
    state["last_run"] = report
    save_state(state)
    (DATA / "observability").mkdir(exist_ok=True)
    prev = {}
    if (DATA / "lawgo_api_sync.json").exists():
        try:
            prev = json.loads((DATA / "lawgo_api_sync.json").read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            prev = {}
    history = (prev.get("history") or [])[-29:] + [report]
    (DATA / "lawgo_api_sync.json").write_text(
        json.dumps({"schema": "letslaw.api_sync.v1", "updated_at": now, "last": report, "history": history},
                   ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
