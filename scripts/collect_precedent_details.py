#!/usr/bin/env python3
"""scripts/collect_precedent_details.py — 판례 '전문' 수집·구조화 (RULE #78).

지금까지 수집은 목록 API(lawSearch.do)로 사건번호·사건명만 받아 두고,
상세(판시사항·판결요지)는 하루 20건씩 최근 것만 채웠다. 그래서 판례 176,078건 중
형량·심급·장소·인물을 뽑아낼 원문이 사실상 없었다.

이 스크립트는 lawService.do(JSON)의 **판례내용(전문)** 을 받아
`scripts/case_extract.py` 로 구조화하고 `data/analysis/rec/<블록>.json` 에 쌓는다.

- 우선순위: 하급심 형사(고합·고단·노) → 대법원 형사(도) → (--scope old) 2000년 이전
- 상태는 `data/collect_state.json` 의 `detail_analysis` 에 남겨 중단·재개가 멱등하다
- 원문은 저장소 밖(`$LETSLAW_RAW_DIR`, 기본 <repo>/../law-raw)에 두고, 저장소에는 구조화 결과만
- 한 실행에 처리할 건수를 `--limit` 으로 제한한다(기본 700건 ≈ 4분).
"""
from __future__ import annotations

import argparse
import json
import os
import sqlite3
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import quote
from urllib.request import Request, urlopen

KST = timezone(timedelta(hours=9))
ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
SOURCE_DB = DATA / "lawgo_prec.db"
STATE_PATH = DATA / "collect_state.json"
RAW_DIR = Path(os.environ.get("LETSLAW_RAW_DIR") or (ROOT.parent.parent / "law-raw"))
OC = os.environ.get("LETSLAW_OC", "pyw31337")
HEADERS = {
    "User-Agent": "Mozilla/5.0 (LetsLaw legal archive; +https://pyw31337.github.io/law/)",
    "Referer": "https://pyw31337.github.io/",
    "Origin": "https://pyw31337.github.io",
}
sys.path.insert(0, str(Path(__file__).resolve().parent))
import case_extract  # noqa: E402
import case_headline  # noqa: E402
import case_store  # noqa: E402

CRIM_SQL = (
    "d.case_no LIKE '%고합%' OR d.case_no LIKE '%고단%' OR d.case_no LIKE '%고정%' "
    "OR d.case_no LIKE '%도%' OR d.case_no LIKE '%노%'"
)


def load_state() -> dict:
    try:
        return json.loads(STATE_PATH.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}


def save_state(state: dict) -> None:
    tmp = STATE_PATH.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(state, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    tmp.replace(STATE_PATH)


def record_missing_marks(state: dict, missing_marks: set[str]) -> None:
    # setdefault면 detail_missing 키가 이미 있을 때 새 실패 표시가 버려져 같은 항목을 재시도한다.
    # 개수를 자르지 않는다. 5,000건에서 자르면 앞쪽 항목이 다시 후보로 올라와 매일 같은 실패를 반복한다.
    state["detail_missing"] = sorted(set(state.get("detail_missing") or []) | missing_marks)


FAIL_RUNS = 3


def reset_unverified_marks(state: dict) -> int:
    """예전 실패 표시에는 일시적인 접속 오류도 섞여 있다. 일반 사건번호 건만 한 번 다시 시도하게 푼다."""
    state["detail_missing_verified"] = True
    marks = set(state.get("detail_missing") or [])
    if not marks:
        return 0
    src = sqlite3.connect(SOURCE_DB, timeout=60)
    normal = {r[0] for r in src.execute(
        "SELECT id FROM lawgo_decisions WHERE case_no GLOB '[0-9]*'")}
    src.close()
    state["detail_missing"] = sorted(marks - normal)
    return len(marks & normal)


def record_failures(state: dict, failed_ids: set[str], ok_ids: set[str]) -> set[str]:
    """접속 실패 횟수를 센다. 서로 다른 실행에서 FAIL_RUNS 번 실패한 건은 '전문 없음'으로 넘긴다
    (항상 오류를 내는 건이 후보 앞자리를 계속 차지하지 않게)."""
    counts = {k: v for k, v in (state.get("detail_failures") or {}).items() if k not in ok_ids}
    for ident in failed_ids:
        counts[ident] = counts.get(ident, 0) + 1
    given_up = {k for k, v in counts.items() if v >= FAIL_RUNS}
    state["detail_failures"] = {k: v for k, v in sorted(counts.items()) if k not in given_up}
    return given_up


class FetchFailed(Exception):
    """접속 오류로 확인하지 못함 — '전문 없음'으로 표시하지 않고 다음 실행에서 다시 본다."""


def fetch_detail(seq: str, attempt: int = 3) -> dict | None:
    """판례 전문. 서버가 정상 응답했지만 전문이 없으면 None, 접속에 실패하면 FetchFailed."""
    url = f"https://www.law.go.kr/DRF/lawService.do?OC={quote(OC)}&target=prec&ID={seq}&type=JSON"
    for k in range(attempt):
        try:
            with urlopen(Request(url, headers=HEADERS), timeout=25) as resp:
                payload = json.loads(resp.read().decode("utf-8", "replace"))
            body = payload.get("PrecService")
            return body if isinstance(body, dict) else None
        except (HTTPError, URLError, TimeoutError, json.JSONDecodeError):
            time.sleep(1.5 + 2 * k)
    raise FetchFailed(seq)


def candidates(limit: int, scope: str, skip: set[str]) -> list[tuple]:
    src = sqlite3.connect(SOURCE_DB, timeout=60)
    where = "WHERE 1=1"
    if scope == "criminal":
        where += f" AND ({CRIM_SQL})"
    elif scope == "old":
        where += f" AND ({CRIM_SQL}) AND d.decided < '2000'"
    elif scope == "recent":
        where += " AND d.decided >= '2010'"
    order = "d.decided ASC" if scope == "old" else "d.decided DESC"
    sql = (
        "SELECT d.id, d.case_no, d.title, d.court, d.decided, COALESCE(d.refs,'') FROM lawgo_decisions d "
        + where +
        " ORDER BY (CASE "
        # 국세 판례('서울행정법원-2024-구단-67316', '서울행정법원2024구합358')와 사건번호 없는 건은 이 API 로
        # 전문이 거의 나오지 않는다(2026-12-22 실측: 실패 표시 4,441건 중 4,420건). 버리지 않고 맨 뒤로 미룬다.
        "  WHEN COALESCE(d.case_no,'') NOT GLOB '[0-9]*' THEN 3 "
        "  WHEN d.case_no LIKE '%고합%' OR d.case_no LIKE '%고단%' OR d.case_no LIKE '%고정%'"
        "       OR d.case_no LIKE '%노%' THEN 0 "
        "  WHEN d.case_no LIKE '%도%' THEN 1 ELSE 2 END), " + order + ", d.id"
    )
    rows = src.execute(sql).fetchall()
    src.close()
    out = [r for r in rows if r[0] not in skip]
    if not out and scope == "auto":
        for fallback in ("recent", "all"):
            out = candidates(limit, fallback, skip)
            if out:
                print(f"[prec-detail] scope auto → {fallback}")
                break
    return out[:limit]


def save_raw(seq: str, text: str) -> None:
    try:
        folder = RAW_DIR / datetime.now(KST).strftime("%Y-%m")
        folder.mkdir(parents=True, exist_ok=True)
        (folder / f"{seq}.txt").write_text(text, encoding="utf-8")
    except OSError:
        pass


DEADLINE = None            # time.monotonic() 기준 종료 시각 (main 에서 설정)


class Skipped(Exception):
    """마감 시각이 지나 요청하지 않음."""


def work(row: tuple) -> tuple[str, dict] | None:
    if DEADLINE is not None and time.monotonic() > DEADLINE:
        raise Skipped()
    ident, case_no, title, court, decided, refs = row
    seq = str(ident).split(":", 1)[-1]
    body = fetch_detail(seq)
    if not body:
        return None
    text = body.get("판례내용") or ""
    rec = case_extract.analyse(
        text, body.get("사건번호") or case_no, body.get("법원명") or court,
        body.get("사건명") or title, body.get("선고일자") or decided,
        refs=body.get("참조조문") or refs or "",
        ctype=body.get("사건종류명") or "", jtype=body.get("판결유형") or "",
    )
    rec["id"] = ident
    if text:
        rec["hl"] = case_headline.record_parts(text, rec)
        save_raw(seq, text)
    return seq, rec


def reparse() -> int:
    """저장된 원문으로 추출 규칙만 다시 적용한다(규칙을 고쳤을 때 전체 재수집 없이 반영)."""
    records = case_store.load_all()
    month_dirs = sorted([p for p in RAW_DIR.glob("*") if p.is_dir()], reverse=True) if RAW_DIR.exists() else []
    writer = case_store.Writer()
    changed = 0
    for seq, rec in records.items():
        path = None
        for folder in month_dirs:
            cand = folder / f"{seq}.txt"
            if cand.exists():
                path = cand
                break
        if not path:
            continue
        text = path.read_text(encoding="utf-8")
        new = case_extract.analyse(text, rec.get("case_no") or "", rec.get("court") or "",
                                   rec.get("title") or "", rec.get("decided") or "",
                                   refs=rec.get("refs") or "", ctype=rec.get("ctype") or "",
                                   jtype=rec.get("jtype") or "")
        new["id"] = rec.get("id") or f"prec:{seq}"
        new["hl"] = case_headline.record_parts(text, new)
        writer.add(seq, new)
        changed += 1
    writer.flush()
    return changed


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=700)
    ap.add_argument("--workers", type=int, default=3)
    ap.add_argument("--scope", default="criminal", choices=["criminal", "old", "recent", "all", "auto"])
    ap.add_argument("--reparse", action="store_true", help="저장된 원문으로 추출만 다시 실행")
    ap.add_argument("--deadline-minutes", type=float, default=17,
                    help="이 시간이 지나면 남은 건을 접고 저장한다(워크플로 단계 상한 20분보다 짧게)")
    args = ap.parse_args()

    if args.reparse:
        n = reparse()
        print(f"[prec-detail] reparse {n}건")
        return 0

    global DEADLINE
    DEADLINE = time.monotonic() + args.deadline_minutes * 60
    state0 = load_state()
    if not state0.get("detail_missing_verified"):
        released = reset_unverified_marks(state0)
        save_state(state0)
        print(f"[prec-detail] 예전 실패 표시 {released}건을 다시 시도 대상으로 되돌림")
    missing_marks = set(state0.get("detail_missing") or [])
    skip = case_store.seen_ids() | missing_marks
    rows = candidates(args.limit, args.scope, skip)
    if not rows:
        print("[prec-detail] 처리할 후보가 없습니다.")
        return 0
    now = datetime.now(KST).isoformat(timespec="seconds")
    writer = case_store.Writer()
    saved = missing = done = failed = skipped = 0
    failed_ids: set[str] = set()
    ok_ids: set[str] = set()
    t0 = time.time()
    with ThreadPoolExecutor(max_workers=max(1, args.workers)) as pool:
        futures = [pool.submit(work, row) for row in rows]
        futures_row_id = {f: row[0] for f, row in zip(futures, rows)}
        for fut in as_completed(futures):
            try:
                item = fut.result()
            except Skipped:
                skipped += 1
                continue
            except FetchFailed:
                failed += 1
                failed_ids.add(futures_row_id[fut])
                continue
            except Exception as exc:
                print(f"[warn] {exc}", file=sys.stderr)
                continue
            done += 1
            ok_ids.add(futures_row_id[fut])
            if item is None:
                missing += 1
                ident = futures_row_id.get(fut)
                if ident:
                    missing_marks.add(ident)
                continue
            writer.add(*item)
            saved += 1
            if saved % 250 == 0 and not item[1].get("_flushed"):
                writer.flush()          # 중간에 끊겨도 여기까지는 남는다
            if done % 100 == 0:
                print(f"[prec-detail] {done}/{len(rows)} saved={saved} missing={missing} "
                      f"{done / max(1e-6, time.time() - t0):.1f}/s", flush=True)
    blocks = writer.flush()

    state = load_state()
    st = state.setdefault("detail_analysis", {})
    total = len(case_store.seen_ids())
    # 대부분이 실패한 날은 서버 장애이므로 개별 건의 실패로 세지 않는다
    outage = failed > max(20, done)
    missing_marks |= record_failures(state, set() if outage else failed_ids, ok_ids)
    record_missing_marks(state, missing_marks)
    st.update({"at": now, "last_scope": args.scope, "last_rows": len(rows), "last_saved": saved,
               "last_missing": missing, "last_failed": failed, "last_skipped": skipped,
               "blocks_written": blocks, "total_analysed": total})
    state["detail_analysis"] = st
    save_state(state)
    if outage:
        print(f"::warning::판례 전문 요청 {failed}건 접속 실패 — 다음 실행에서 다시 시도합니다", flush=True)
    print(json.dumps({"at": now, "rows": len(rows), "saved": saved, "missing": missing,
                      "failed": failed, "skipped": skipped,
                      "seconds": round(time.time() - t0, 1), "total_analysed": total}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
