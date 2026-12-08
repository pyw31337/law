#!/usr/bin/env python3
"""
scripts/collect_lawgo_full.py
국가법령정보 OPEN API 카탈로그 전체를 한 번에 받아 원장 DB 에 넣는다(초기 구축용 일괄 수집).

일일 증분은 collect_lawgo_api.py 가 페이지 커서를 조금씩 밀며 한다. 이 스크립트는 그와 별개로
"카탈로그 총건수(totalCnt)까지 전 구간"을 병렬로 받아 채운다.

- 받은 페이지는 `work/bulk_<target>/p00001.json.gz` 로 남긴다(체크포인트). 중간에 끊겨도 없는 페이지부터 다시 받는다.
- DB 반영은 페이지 순서대로 하고, 반영한 페이지는 progress.json 에 적어 두 번 넣지 않는다(멱등 upsert).
- 판례는 data/lawgo_prec.db 로 저장한다(lawdb.py — GitHub 100MB 파일 제한).
- 사이트를 과하게 두드리지 않도록 동시 요청 수(--workers)와 요청 간 간격(--gap)을 둔다.

  python3 scripts/collect_lawgo_full.py --target prec --workers 6 --seconds 240
"""
from __future__ import annotations

import argparse
import gzip
import json
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone, timedelta
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import quote
from urllib.request import Request, urlopen

sys.path.insert(0, str(Path(__file__).resolve().parent))
import lawdb  # noqa: E402

KST = timezone(timedelta(hours=9))
ROOT = Path(__file__).resolve().parents[1]
SPOOL_ROOT = ROOT / "work"
OC = "pyw31337"
UA = "Mozilla/5.0 (LetsLaw legal archive; +https://pyw31337.github.io/law/)"
HEADERS = {
    "User-Agent": UA,
    "Referer": "https://pyw31337.github.io/",
    "Origin": "https://pyw31337.github.io",
}
SEARCH_URL = f"https://www.law.go.kr/DRF/lawSearch.do?OC={quote(OC)}&target={{target}}&type=JSON&display={{display}}&sort=ddes&page={{page}}"

from collect_lawgo_api import TARGETS, body_of, upsert_rows  # noqa: E402

_print_lock = threading.Lock()


def log(msg: str) -> None:
    with _print_lock:
        print(msg, flush=True)


def fetch_json(url: str, timeout: int = 30, attempt: int = 4):
    """한 페이지를 받는다. 실패하면 물러났다가 다시(1s·3s·7s)."""
    last = None
    for k in range(attempt):
        try:
            with urlopen(Request(url, headers=HEADERS), timeout=timeout) as resp:
                return json.loads(resp.read().decode("utf-8", "replace"))
        except (HTTPError, URLError, TimeoutError, json.JSONDecodeError) as exc:
            last = exc
            if isinstance(exc, HTTPError) and exc.code in (403, 429):
                time.sleep(5 + 5 * k)
            else:
                time.sleep(1.5 + 2.5 * k)
    log(f"[warn] page fetch failed: {url.split('&page=')[-1]} {type(last).__name__}: {last}")
    return None


def spool_dir(target: str, display: int) -> Path:
    d = SPOOL_ROOT / f"bulk_{target}_{display}"
    d.mkdir(parents=True, exist_ok=True)
    return d


def progress_path(d: Path) -> Path:
    return d / "progress.json"


def load_progress(d: Path) -> dict:
    p = progress_path(d)
    if p.exists():
        try:
            return json.loads(p.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            pass
    return {"pages": 0, "catalog": 0, "fetched": 0, "ingested": 0, "done": False}


def save_progress(d: Path, prog: dict) -> None:
    tmp = progress_path(d).with_suffix(".tmp")
    tmp.write_text(json.dumps(prog, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    tmp.replace(progress_path(d))


def page_file(d: Path, page: int) -> Path:
    return d / f"p{page:05d}.json.gz"


def write_page(d: Path, page: int, total: int, rows: list) -> None:
    payload = {"page": page, "total": total, "rows": rows}
    tmp = page_file(d, page).with_suffix(".tmp")
    with gzip.open(tmp, "wt", encoding="utf-8") as fh:
        json.dump(payload, fh, ensure_ascii=False)
    tmp.replace(page_file(d, page))


def read_page(d: Path, page: int) -> dict | None:
    path = page_file(d, page)
    if not path.exists():
        return None
    try:
        with gzip.open(path, "rt", encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, json.JSONDecodeError):
        return None


def probe(target: str, display: int) -> tuple[int, list]:
    """카탈로그 총건수와 1페이지 행을 받아 전체 페이지 수를 정한다."""
    payload = fetch_json(SEARCH_URL.format(target=target, display=display, page=1))
    if not payload:
        raise SystemExit(f"[{target}] 카탈로그를 읽지 못했습니다(네트워크·Referer 확인).")
    body, rows = body_of(payload, target)
    total = int(str(body.get("totalCnt") or 0) or 0)
    return total, rows


def fetch_pages(target: str, display: int, d: Path, prog: dict, workers: int, gap: float, deadline: float) -> None:
    total_pages = max(1, (prog["pages"] + display - 1) // display)
    have = {p for p in range(1, total_pages + 1) if page_file(d, p).exists()}
    todo = [p for p in range(1, total_pages + 1) if p not in have]
    log(f"[{target}] 전체 {prog['catalog']:,}건 / {total_pages:,}페이지 · 받은 {len(have):,} · 남음 {len(todo):,}")
    if not todo:
        return

    def job(page: int):
        if time.time() > deadline:
            return page, "skip"
        payload = fetch_json(SEARCH_URL.format(target=target, display=display, page=page))
        if not payload:
            return page, "fail"
        body, rows = body_of(payload, target)
        total = int(str(body.get("totalCnt") or 0) or 0)
        if not rows:
            return page, "empty"
        write_page(d, page, total, rows)
        time.sleep(gap)
        return page, "ok"

    ok = fail = 0
    done = 0
    with ThreadPoolExecutor(max_workers=workers) as ex:
        futures = [ex.submit(job, p) for p in todo]
        for fut in as_completed(futures):
            page, status = fut.result()
            done += 1
            if status == "ok":
                ok += 1
            elif status in ("fail", "empty"):
                fail += 1
            if done % 40 == 0 or done == len(todo):
                log(f"[{target}] 수집 {done:,}/{len(todo):,} (ok {ok:,} · fail {fail:,})")
            if time.time() > deadline and done < len(todo):
                log(f"[{target}] 시간 예산 도달 — 남은 페이지는 다음 실행에서 이어서")
                break
    prog["fetched"] = len({p for p in range(1, total_pages + 1) if page_file(d, p).exists()})
    save_progress(d, prog)


def ingest_pages(target: str, display: int, d: Path, prog: dict, deadline: float, classify: bool) -> None:
    total_pages = max(1, (prog["pages"] + display - 1) // display)
    conn = lawdb.connect(target)          # prec 는 lawgo_prec.db, 나머지는 statutes_master.db
    before = conn.execute("SELECT count(*) FROM lawgo_decisions WHERE kind=?", (target,)).fetchone()[0]
    added = refreshed = 0
    pages_done = 0
    for page in range(1, total_pages + 1):
        if page <= prog.get("ingested_page", 0):
            continue
        payload = read_page(d, page)
        if payload is None:
            continue
        rows = payload.get("rows") or []
        if rows:
            ins, upd = upsert_rows(conn, target, rows, payload.get("total") or prog["catalog"])
            added += ins
            refreshed += upd
        pages_done += 1
        prog["ingested_page"] = page
        if pages_done % 50 == 0:
            save_progress(d, prog)
            log(f"[{target}] 반영 {page:,}/{total_pages:,}페이지 · 새 {added:,} · 갱신 {refreshed:,}")
        if time.time() > deadline:
            log(f"[{target}] 시간 예산 도달 — 남은 페이지 반영은 다음 실행에서")
            break
    prog["ingested"] = prog.get("ingested_page", 0)
    save_progress(d, prog)
    after = conn.execute("SELECT count(*) FROM lawgo_decisions WHERE kind=?", (target,)).fetchone()[0]
    log(f"[{target}] DB {after:,}건 (시작 {before:,} · 새 {added:,} · 갱신 {refreshed:,})")

    if classify and prog.get("ingested_page", 0) >= total_pages:
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        from law_taxonomy import classify as classify_one  # RULE #77

        todo = conn.execute(
            "SELECT id, title, case_no, summary FROM lawgo_decisions WHERE kind=? AND (cat IS NULL OR cat='')",
            (target,)).fetchall()
        for ident, title, case_no, summary in todo:
            conn.execute("UPDATE lawgo_decisions SET cat=? WHERE id=?",
                         (classify_one(title or "", body=summary or ""), ident))
        conn.commit()
        log(f"[{target}] 분야 분류 {len(todo):,}건")
    conn.execute("PRAGMA optimize")
    conn.close()


def migrate_prec_from_main() -> int:
    """예전에 statutes_master.db 에 있던 판례 행을 판례 원장 파일로 옮긴다(멱등)."""
    if not lawdb.MAIN_DB.exists():
        return 0
    import sqlite3

    main = sqlite3.connect(lawdb.MAIN_DB)
    try:
        n = main.execute("SELECT count(*) FROM lawgo_decisions WHERE kind='prec'").fetchone()[0]
    except sqlite3.OperationalError:
        return 0
    if not n:
        return 0
    prec = lawdb.connect("prec")
    rows = main.execute(
        "SELECT id, kind, case_no, title, court, decided, summary, official_url, cat, src, refs, detail"
        " FROM lawgo_decisions WHERE kind='prec'").fetchall()
    prec.executemany(
        "INSERT INTO lawgo_decisions (id, kind, case_no, title, court, decided, summary, official_url, cat, src, refs, detail)"
        " VALUES (?,?,?,?,?,?,?,?,?,?,?,?)"
        " ON CONFLICT(id) DO UPDATE SET case_no=excluded.case_no, title=excluded.title,"
        " court=COALESCE(NULLIF(excluded.court,''), court), decided=excluded.decided,"
        " summary=CASE WHEN length(COALESCE(excluded.summary,''))>length(COALESCE(summary,'')) THEN excluded.summary ELSE summary END,"
        " cat=COALESCE(NULLIF(excluded.cat,''), cat)",
        rows)
    prec.commit()
    prec.close()
    main.execute("DELETE FROM lawgo_decisions WHERE kind='prec'")
    main.commit()
    main.close()
    log(f"[migrate] 판례 {n:,}건을 data/lawgo_prec.db 로 옮겼습니다")
    return n


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--target", default="prec", help="수집 대상 유형(기본 prec)")
    ap.add_argument("--display", type=int, default=100, help="페이지당 건수")
    ap.add_argument("--workers", type=int, default=6, help="동시 요청 수")
    ap.add_argument("--gap", type=float, default=0.05, help="요청 사이 간격(초)")
    ap.add_argument("--seconds", type=int, default=240, help="이번 실행에 쓸 시간(초)")
    ap.add_argument("--no-migrate", action="store_true")
    ap.add_argument("--no-classify", action="store_true")
    args = ap.parse_args()

    started = time.time()
    deadline = started + args.seconds
    target = args.target
    if target not in TARGETS:
        raise SystemExit(f"지원하지 않는 대상: {target}")

    if not args.no_migrate and target in lawdb.PREC_KINDS:
        migrate_prec_from_main()

    d = spool_dir(target, args.display)
    prog = load_progress(d)
    if not prog.get("pages"):
        total, rows = probe(target, args.display)
        prog.update({"pages": total, "catalog": total, "ingested_page": 0})
        if rows:
            write_page(d, 1, total, rows)
        save_progress(d, prog)
        log(f"[{target}] 카탈로그 총건수 {total:,}건")
    elif not page_file(d, 1).exists() and prog.get("ingested_page", 0) < 1:
        total, rows = probe(target, args.display)
        if rows:
            write_page(d, 1, total, rows)

    fetch_pages(target, args.display, d, prog, args.workers, args.gap, deadline)
    ingest_pages(target, args.display, d, prog, deadline, not args.no_classify)

    total_pages = max(1, (prog["pages"] + args.display - 1) // args.display)
    complete = prog.get("ingested_page", 0) >= total_pages and prog["fetched"] >= total_pages
    report = {
        "target": target, "catalog": prog["catalog"], "pages": total_pages,
        "fetched": prog.get("fetched", 0), "ingested_page": prog.get("ingested_page", 0),
        "complete": complete, "elapsed_s": round(time.time() - started, 1),
        "at": datetime.now(KST).isoformat(timespec="seconds"),
    }
    log(json.dumps(report, ensure_ascii=False))
    if complete:
        log(f"[{target}] 전체 페이지 수집·반영 완료 — 스풀 정리")
        for f in d.glob("p*.json.gz"):
            f.unlink()
        prog["done"] = True
        save_progress(d, prog)
    return 0 if complete else 2


if __name__ == "__main__":
    raise SystemExit(main())
