#!/usr/bin/env python3
"""역대 법안·특별법 통합 원장 수집기 (렛츠로).

열린국회정보 Open API 를 실제로 호출해 제10대~제22대 의안을 전수 수집하고,
정부(대통령)·소관부처·장관·계도기간·현행/종료·처벌·특별법·부동산 태그를
구조화해 `data/laws_ledger.db` 에 적재한다.

  사용
    python3 scripts/collect_laws_ledger.py list   [--ages 10-22] [--budget 240]
    python3 scripts/collect_laws_ledger.py prom   [--budget 240] [--limit N]
    python3 scripts/collect_laws_ledger.py enrich
    python3 scripts/collect_laws_ledger.py export
    python3 scripts/collect_laws_ledger.py status

API (키 없이도 5건/호출 동작, 확인됨):
  - TVBPMBILL11  의안 통합검색 (AGE 필수) — 대수별 전체 의안
  - ALLBILL      의안 통합정보   (BILL_NO 필수) — 공포일·공포번호·정부이송일
  - BILLINFODETAIL 의안 상세정보 (BILL_ID) — 위와 같은 공포 정보 + 심사 단계

설계 원칙 (AGENTS.md RULE #75/#76):
  - 가짜 카운터 금지: 모든 수치는 실제 API 응답 행 수와 SQLite count 로만 기록한다.
  - 멱등: 페이지 커서와 단계 진행을 `data/laws_ledger_state.json` 에 남겨 중단 후 이어받는다.
  - 확인 불가한 과거 장관은 '확인 불가'로 두고 추정하지 않는다.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sqlite3
import sys
import threading
import time
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path

KST = timezone(timedelta(hours=9))
ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
DB_PATH = DATA / "laws_ledger.db"
STATE_PATH = DATA / "laws_ledger_state.json"
REF = ROOT / "scripts" / "reference"
API = "https://open.assembly.go.kr/portal/openapi/"
UA = "LetsLaw/4.0 (+https://pyw31337.github.io/law/)"
PAGE = 5  # 키 없는 호출의 실제 상한(실측). KEY 가 있으면 1000.
KEY = os.environ.get("ASSEMBLY_KEY", "").strip()
if KEY:
    PAGE = 1000

_lock = threading.Lock()


# ---------------------------------------------------------------- API 호출
def api(svc: str, params: dict, tries: int = 4, timeout: int = 40):
    q = {"Type": "json", "pIndex": params.pop("pIndex", 1), "pSize": params.pop("pSize", PAGE)}
    q.update(params)
    if KEY:
        q["KEY"] = KEY
    url = API + svc + "?" + urllib.parse.urlencode(q)
    last = None
    for n in range(tries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                data = json.loads(resp.read().decode("utf-8", "replace"))
            if svc in data:
                head = data[svc][0]["head"][0]
                rows = data[svc][1]["row"] if len(data[svc]) > 1 else []
                return int(head.get("list_total_count") or 0), rows
            code = (data.get("RESULT") or {}).get("CODE")
            if code == "INFO-200":  # 해당 데이터 없음
                return 0, []
            last = ValueError(f"{code} {(data.get('RESULT') or {}).get('MESSAGE')}")
        except Exception as exc:  # noqa: BLE001
            last = exc
            time.sleep(1.5 * (n + 1))
    raise RuntimeError(f"{svc} {params} 실패: {last}")


def clean(value) -> str:
    if value is None:
        return ""
    text = re.sub(r"<[^>]+>", " ", str(value))
    return re.sub(r"\s+", " ", text).strip()


# ---------------------------------------------------------------- DB
DDL = """
CREATE TABLE IF NOT EXISTS bills (
  bill_id TEXT PRIMARY KEY,
  bill_no TEXT,
  age INTEGER,
  bill_name TEXT,
  bill_kind TEXT,
  proposer TEXT,
  proposer_kind TEXT,
  rst_proposer TEXT,
  committee TEXT,
  committee_dt TEXT,
  committee_proc_dt TEXT,
  propose_dt TEXT,
  proc_result TEXT,
  proc_dt TEXT,
  law_submit_dt TEXT,
  law_present_dt TEXT,
  law_proc_dt TEXT,
  law_proc_result TEXT,
  cmt_proc_result TEXT,
  pass_gubun TEXT, vote_total INTEGER, vote_yes INTEGER, vote_no INTEGER, vote_abs INTEGER, member_tcnt INTEGER,
  prom_dt TEXT,
  prom_no TEXT,
  prom_law_name TEXT,
  gov_transfer_dt TEXT,
  link TEXT,
  fetched_at TEXT
);
CREATE INDEX IF NOT EXISTS ix_bills_age ON bills(age);
CREATE INDEX IF NOT EXISTS ix_bills_propose ON bills(propose_dt);
CREATE INDEX IF NOT EXISTS ix_bills_proc ON bills(proc_result);
CREATE TABLE IF NOT EXISTS bill_meta (
  key TEXT PRIMARY KEY,
  value TEXT
);
"""


def db() -> sqlite3.Connection:
    DATA.mkdir(parents=True, exist_ok=True)
    # 저장소에는 gz 스냅샷만 두고, 실행할 때 푼다(파일 100MB 제한·저장소 비대 방지).
    if not DB_PATH.exists() and (DATA / "laws_ledger.db.gz").exists():
        import gzip as _gz
        import shutil as _sh
        with _gz.open(DATA / "laws_ledger.db.gz", "rb") as src, open(DB_PATH, "wb") as dst:
            _sh.copyfileobj(src, dst)
    conn = sqlite3.connect(DB_PATH, timeout=60)
    conn.execute("PRAGMA temp_store=MEMORY")
    conn.executescript(DDL); [conn.execute(f"ALTER TABLE bills ADD COLUMN {c} INTEGER") for c in ("vote_total", "vote_yes", "vote_no", "vote_abs", "member_tcnt") if c not in {r[1] for r in conn.execute("PRAGMA table_info(bills)")}]
    return conn


def load_state() -> dict:
    if STATE_PATH.exists():
        return json.loads(STATE_PATH.read_text(encoding="utf-8"))
    return {"list": {}, "prom": {"cursor": 0, "done": False}, "runs": []}


def save_state(state: dict) -> None:
    STATE_PATH.write_text(json.dumps(state, ensure_ascii=False, indent=1), encoding="utf-8")


def set_meta(conn: sqlite3.Connection, key: str, value) -> None:
    conn.execute("INSERT INTO bill_meta(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                 (key, json.dumps(value, ensure_ascii=False)))
    conn.commit()   # 커밋하지 않고 닫으면 기록이 통째로 사라진다(2026-12-22 실측: bill_meta 0행)


def get_meta(conn: sqlite3.Connection, key: str, default=None):
    row = conn.execute("SELECT value FROM bill_meta WHERE key=?", (key,)).fetchone()
    return json.loads(row[0]) if row else default


# ---------------------------------------------------------------- 1) 목록
ROW_MAP = {
    "BILL_ID": "bill_id", "BILL_NO": "bill_no", "AGE": "age", "BILL_NAME": "bill_name",
    "BILL_KIND": "bill_kind", "PROPOSER": "proposer", "PROPOSER_KIND": "proposer_kind",
    "RST_PROPOSER": "rst_proposer", "CURR_COMMITTEE": "committee", "COMMITTEE_DT": "committee_dt",
    "COMMITTEE_PROC_DT": "committee_proc_dt", "PROPOSE_DT": "propose_dt",
    "PROC_RESULT_CD": "proc_result", "PROC_DT": "proc_dt", "LAW_SUBMIT_DT": "law_submit_dt",
    "LAW_PRESENT_DT": "law_present_dt", "LAW_PROC_DT": "law_proc_dt",
    "LAW_PROC_RESULT_CD": "law_proc_result", "CMT_PROC_RESULT_CD": "cmt_proc_result",
    "PASS_GUBUN": "pass_gubun", "LINK_URL": "link", "VOTE_TCNT": "vote_total", "YES_TCNT": "vote_yes", "NO_TCNT": "vote_no", "BLANK_TCNT": "vote_abs", "MEMBER_TCNT": "member_tcnt",
}


def bill_tuple(row: dict, now: str) -> tuple:
    out = {}
    for src, dst in ROW_MAP.items():
        val = row.get(src)
        out[dst] = int(val) if dst in ("age", "vote_total", "vote_yes", "vote_no", "vote_abs", "member_tcnt") and str(val).isdigit() else clean(val)
    out["bill_id"] = clean(row.get("BILL_ID"))
    if out.get("link", "").startswith("http://"):
        out["link"] = out["link"].replace("http://", "https://", 1)
    cols = ["bill_id", "bill_no", "age", "bill_name", "bill_kind", "proposer", "proposer_kind",
            "rst_proposer", "committee", "committee_dt", "committee_proc_dt", "propose_dt",
            "proc_result", "proc_dt", "law_submit_dt", "law_present_dt", "law_proc_dt",
            "law_proc_result", "cmt_proc_result", "pass_gubun", "vote_total", "vote_yes", "vote_no", "vote_abs", "member_tcnt"]
    return tuple(out.get(c) for c in cols) + (out.get("link"), now)


UPSERT = """INSERT INTO bills (bill_id,bill_no,age,bill_name,bill_kind,proposer,proposer_kind,rst_proposer,
committee,committee_dt,committee_proc_dt,propose_dt,proc_result,proc_dt,law_submit_dt,law_present_dt,
law_proc_dt,law_proc_result,cmt_proc_result,pass_gubun,vote_total,vote_yes,vote_no,vote_abs,member_tcnt,link,fetched_at)
VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
ON CONFLICT(bill_id) DO UPDATE SET
 bill_no=excluded.bill_no, age=excluded.age, bill_name=excluded.bill_name, bill_kind=excluded.bill_kind,
 proposer=excluded.proposer, proposer_kind=excluded.proposer_kind, rst_proposer=excluded.rst_proposer,
 committee=excluded.committee, committee_dt=excluded.committee_dt,
 committee_proc_dt=excluded.committee_proc_dt, propose_dt=excluded.propose_dt,
 proc_result=excluded.proc_result, proc_dt=excluded.proc_dt, law_submit_dt=excluded.law_submit_dt,
 law_present_dt=excluded.law_present_dt, law_proc_dt=excluded.law_proc_dt,
 law_proc_result=excluded.law_proc_result, cmt_proc_result=excluded.cmt_proc_result,
 pass_gubun=excluded.pass_gubun, vote_total=COALESCE(excluded.vote_total, bills.vote_total), vote_yes=COALESCE(excluded.vote_yes, bills.vote_yes), vote_no=COALESCE(excluded.vote_no, bills.vote_no), vote_abs=COALESCE(excluded.vote_abs, bills.vote_abs), member_tcnt=COALESCE(excluded.member_tcnt, bills.member_tcnt), link=excluded.link, fetched_at=excluded.fetched_at"""


# 대수별 의안번호 범위 (실측: AGE별 최신 의안번호까지. 10~17대는 4자리, 18대~는 5자리 일련번호)
BILL_RANGES = {
    10: (100001, 100300), 11: (110001, 110900), 12: (120001, 120639), 13: (130001, 131436),
    14: (140001, 141436), 15: (150001, 152569), 16: (160001, 163170), 17: (170001, 178368),
    18: (1800001, 1814762), 19: (1900001, 1918733), 20: (2000001, 2024996), 21: (2100001, 2126707),
    22: (2200001, 2224028),
}


CURRENT_AGE = max(BILL_RANGES)
NEW_BACKTRACK = 300     # 늦게 등록되는 의안을 놓치지 않게 마지막 번호보다 이만큼 앞에서 시작
NEW_END_GAP = 200       # '자료 없음'이 이만큼 이어지면 끝으로 본다(22대 실측 최대 빈 구간 24)
FAIL_BATCHES = 2        # 묶음 전체가 이만큼 연속 실패하면 API 장애로 보고 접는다


def _bill_by_no(age: int, no: int):
    """의안번호 하나를 정확히 조회. 자료가 없으면 None, 호출이 실패하면 예외.
    (키 없이도 페이지 이동은 안 되지만 BILL_NO 필터는 동작한다 — 실측 확인)"""
    _, rows = api("TVBPMBILL11", {"AGE": age, "BILL_NO": no, "pIndex": 1, "pSize": PAGE}, tries=2, timeout=15)
    return rows[0] if rows else None


def _fetch_batch(age: int, nos: list[int], workers: int) -> tuple[list[dict], list[int]]:
    """(받은 행, 호출에 실패한 번호). '자료 없음'과 '호출 실패'를 섞지 않는다."""
    def job(no: int):
        try:
            return no, _bill_by_no(age, no), False
        except Exception:  # noqa: BLE001 — 실패 번호는 호출한 쪽이 기록하고 다시 시도한다
            return no, None, True
    with ThreadPoolExecutor(workers) as ex:
        got = list(ex.map(job, nos))
    return [r for _, r, _ in got if r], [no for no, _, bad in got if bad]


def _save_rows(conn: sqlite3.Connection, rows: list[dict], now: str) -> None:
    if rows:
        with conn:
            conn.executemany(UPSERT, [bill_tuple(r, now) for r in rows])


def refresh_current(conn: sqlite3.Connection, age: int, deadline: float, workers: int, now: str) -> dict:
    """현재 국회: 새 의안을 먼저 받고, 남은 시간에 계류 의안의 처리결과를 이어서 갱신한다.

    상한을 숫자로 고정하지 않는다(2224028 고정 때문에 2026-12-16 이후 의안이 빠졌다).
    실패한 번호와 갱신 커서는 bill_meta 에 남겨 다음 실행이 이어받는다.
    """
    lo = BILL_RANGES[age][0]
    known = conn.execute("SELECT max(CAST(bill_no AS INTEGER)) FROM bills WHERE age=?", (age,)).fetchone()[0]
    retry = [int(n) for n in get_meta(conn, "list_failed_nos", [])]
    info = {"known_max": known, "new": 0, "refreshed": 0, "stopped": None}
    before = conn.execute("SELECT count(*) FROM bills WHERE age=?", (age,)).fetchone()[0]
    failed_nos: set[int] = set(retry)
    size, streak = workers * 4, 0

    def run(nos: list[int]) -> list[dict] | None:
        """한 묶음 처리. 더 진행하면 안 될 때(시간·장애) None."""
        nonlocal streak
        if time.time() > deadline:
            info["stopped"] = "budget"
            return None
        rows, failed = _fetch_batch(age, nos, workers)
        _save_rows(conn, rows, now)
        failed_nos.difference_update(nos)
        failed_nos.update(failed)
        streak = streak + 1 if len(failed) == len(nos) else 0
        if streak >= FAIL_BATCHES:
            info["stopped"] = "api_unavailable"
            return None
        return rows

    ok = all(run(retry[i:i + size]) is not None for i in range(0, len(retry), size))
    cursor = max(lo, (known or lo) - NEW_BACKTRACK)
    last_hit = known or lo
    while ok and cursor <= last_hit + NEW_END_GAP:
        batch = list(range(cursor, cursor + size))
        rows = run(batch)
        if rows is None:
            ok = False
            break
        hits = [int(r["BILL_NO"]) for r in rows if str(r.get("BILL_NO") or "").isdigit()]
        # 실패한 번호가 있으면 '끝'이라고 단정하지 않고 그 번호까지는 있는 것으로 본다
        last_hit = max([last_hit] + hits + [n for n in failed_nos if n in range(batch[0], batch[-1] + 1)])
        cursor = batch[-1] + 1
    info["new"] = conn.execute("SELECT count(*) FROM bills WHERE age=?", (age,)).fetchone()[0] - before
    info["max_after"] = conn.execute(
        "SELECT max(CAST(bill_no AS INTEGER)) FROM bills WHERE age=?", (age,)).fetchone()[0]

    if ok:
        pending = [r[0] for r in conn.execute(
            "SELECT CAST(bill_no AS INTEGER) n FROM bills WHERE age=? AND COALESCE(proc_result,'')='' ORDER BY n", (age,))]
        start = int(get_meta(conn, "list_refresh_cursor", 0) or 0)
        queue = [n for n in pending if n > start] + [n for n in pending if n <= start]
        info["pending"] = len(pending)
        for i in range(0, len(queue), size):
            batch = queue[i:i + size]
            rows = run(batch)
            if rows is None:
                break
            info["refreshed"] += len(rows)
            set_meta(conn, "list_refresh_cursor", batch[-1])
    info["failed_nos"] = len(failed_nos)
    set_meta(conn, "list_failed_nos", sorted(failed_nos))
    if info["stopped"] == "api_unavailable":
        print("::warning::열린국회정보 API 응답 없음 — 의안 갱신을 중단하고 직전 원장을 유지합니다", flush=True)
    return info


def scan_age(conn: sqlite3.Connection, age: int, deadline: float, workers: int, now: str, state: dict) -> dict:
    """지난 국회 전수 조회(최초 구축용). 커서를 state 에 남겨 이어받는다."""
    lo, hi = BILL_RANGES[age]
    st = state["list"].setdefault(str(age), {"cursor": lo, "found": 0, "done": False})
    cursor, found, streak, failed_all = max(lo, int(st.get("cursor") or lo)), 0, 0, []
    while cursor <= hi:
        if time.time() > deadline:
            return {"range": [lo, hi], "found": found, "stopped": "budget", "stopped_at": cursor}
        batch = list(range(cursor, min(cursor + workers * 4, hi + 1)))
        rows, failed = _fetch_batch(age, batch, workers)
        _save_rows(conn, rows, now)
        found += len(rows)
        streak = streak + 1 if len(failed) == len(batch) else 0
        if streak >= FAIL_BATCHES:
            return {"range": [lo, hi], "found": found, "stopped": "api_unavailable", "stopped_at": cursor}
        failed_all += failed
        if streak == 0:
            cursor = batch[-1] + 1
            st.update(cursor=cursor, found=st.get("found", 0) + len(rows))
            save_state(state)
    st["done"] = True
    save_state(state)
    return {"range": [lo, hi], "found": found, "failed_nos": len(failed_all)}


def stage_list(ages: list[int], budget_s: int, workers: int = 48, full: bool = False) -> dict:
    """의안 목록 갱신. 현재 국회는 새 의안 → 계류 의안 순서로, 지난 국회는 원장에 없을 때만 전수 조회한다.
    (끝난 국회의 의안은 더 바뀌지 않으므로 매일 다시 받지 않는다. 다시 받으려면 --full)"""
    state = load_state()
    conn = db()
    now = datetime.now(KST).isoformat(timespec="seconds")
    deadline = time.time() + budget_s
    summary = {}
    for age in ages:
        have = conn.execute("SELECT count(*) FROM bills WHERE age=?", (age,)).fetchone()[0]
        if age == CURRENT_AGE:
            summary[age] = refresh_current(conn, age, deadline, workers, now)
        elif have and not full:
            summary[age] = {"skipped": "종료된 국회", "in_db": have}
        else:
            summary[age] = scan_age(conn, age, deadline, workers, now, state)
    total_rows = conn.execute("SELECT count(*) FROM bills").fetchone()[0]
    set_meta(conn, "last_list_run", {"at": now, "ages": summary})
    set_meta(conn, "bills_total", total_rows)
    conn.close()
    return {"ages": summary, "bills_total": total_rows}


# ---------------------------------------------------------------- 2) 공포 정보
PASSED = ("원안가결", "수정가결", "대안가결", "수정안가결", "가결", "본회의가결")


def stage_prom(budget_s: int, limit: int | None = None, workers: int = 24) -> dict:
    state = load_state()
    conn = db()
    started = time.time()
    # 확인했지만 아직 공포 전이던 법안은 prom_dt='' 로 남는다. 현재 국회분은 매번 다시 확인해야
    # '공포 대기'에 멈추지 않는다. 지난 국회분은 더 바뀌지 않으므로 다시 묻지 않는다.
    where = ("(prom_dt IS NULL OR (prom_dt='' AND age=?)) AND (proc_result IN (%s) OR law_proc_result IN (%s))"
             % (",".join("?" * len(PASSED)), ",".join("?" * len(PASSED))))
    rows = conn.execute(f"SELECT bill_no, bill_id, prom_dt IS NOT NULL FROM bills WHERE {where} "
                        "ORDER BY prom_dt IS NOT NULL, age DESC, bill_no DESC",
                        (CURRENT_AGE,) + PASSED + PASSED).fetchall()
    if limit:
        rows = rows[:limit]
    st = state["prom"]
    done_ids = set(st.get("done_ids") or [])
    todo = [(no, bid) for no, bid, recheck in rows if recheck or bid not in done_ids]
    print(f"[prom] 대상 {len(rows)}건 (완료 {len(done_ids)}건 제외, 이번 {len(todo)}건)", flush=True)
    now = datetime.now(KST).isoformat(timespec="seconds")
    written = 0
    idx = 0

    def fetch(item):
        no, bid = item
        try:
            total, data = api("ALLBILL", {"BILL_NO": no, "pIndex": 1, "pSize": PAGE})
            if not data:
                total, data = api("BILLINFODETAIL", {"BILL_ID": bid, "pIndex": 1, "pSize": PAGE})
            return bid, (data[0] if data else None), None
        except Exception as exc:  # noqa: BLE001
            return bid, None, exc

    while idx < len(todo):
        if time.time() - started > budget_s:
            break
        batch = todo[idx:idx + workers * 2]
        with ThreadPoolExecutor(workers) as ex:
            results = list(ex.map(fetch, batch))
        updates = []
        for bid, row, exc in results:
            if exc is not None:
                print(f"[warn] prom {bid}: {exc}", file=sys.stderr)
                continue
            if not row:
                updates.append(("", "", "", "", bid))
                done_ids.add(bid)
                continue
            updates.append((clean(row.get("PROM_DT")), clean(row.get("PROM_NO")),
                            clean(row.get("PROM_LAW_NM") or row.get("PROM_LAW_NAME")),
                            clean(row.get("GVRN_TRSF_DT")), bid))
            done_ids.add(bid)
        with conn:
            conn.executemany("UPDATE bills SET prom_dt=?, prom_no=?, prom_law_name=?, gov_transfer_dt=?, "
                             "fetched_at=? WHERE bill_id=?", [(a, b, c, d, now, e) for a, b, c, d, e in updates])
        written += len(updates)
        idx += len(batch)
        st["done_ids"] = sorted(done_ids)[-400000:]
        save_state(state)
        print(f"[prom] {written}/{len(todo)}", flush=True)

    with_prom = conn.execute("SELECT count(*) FROM bills WHERE prom_dt IS NOT NULL AND prom_dt<>''").fetchone()[0]
    set_meta(conn, "prom_progress", {"at": now, "requested": len(todo), "written": written, "with_prom": with_prom})
    conn.close()
    return {"requested": len(todo), "written": written, "with_prom": with_prom,
            "remaining": len(todo) - idx}


# ---------------------------------------------------------------- 참조 테이블
def load_reference(name: str) -> dict:
    path = REF / name
    if not path.exists():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))


def government_at(date: str, govs: list) -> dict | None:
    if not date:
        return None
    for g in govs:
        start = g.get("start") or ""
        end = g.get("end") or "9999-12-31"
        if start <= date <= end:
            return g
    return None


def minister_at(table: dict, ministry: str, date: str):
    """부처명 + 날짜 → 당시 장관. 표에 없으면 None (추정 금지)."""
    entries = (table.get("ministries") or {}).get(ministry)
    if not entries or not date:
        return None
    for m in entries:
        if (m.get("start") or "") <= date <= (m.get("end") or "9999-12-31"):
            return m
    return None


# ---------------------------------------------------------------- 3) 보강
SPECIAL_PATTERNS = [
    r"특별법", r"특례법", r"특별조치법", r"특별검사", r"특별회계법", r"임시조치법", r"한시법",
]
NON_SPECIAL = [r"특별시", r"특별자치시", r"특별자치도"]

LAW_CLASS = [
    ("특례법", r"특례"),
    ("특별법", r"특별법|특별조치법|특별검사"),
    ("기본법", r"기본법"),
    ("진흥법", r"진흥법"),
    ("촉진법", r"촉진법"),
    ("지원법", r"지원에\s*관한\s*법|지원법"),
    ("처벌법", r"처벌\s*등에\s*관한\s*법"),
    ("일반법", r"."),
]

# 부동산 세부 분야 — 먼저 '부동산 맥락'을 확인한 뒤 분야를 정한다(일반 조세·금융 법안 오분류 방지).
RE_ANCHOR = r"부동산|주택|주거|건축|토지|아파트|오피스텔|분양|재건축|재개발|정비사업|공인중개|부동산등기|등기법|등기특별|등기사항|가등기|경매|임대차|전세|보증금|월세|국토|택지|농지|산지|공동주택|상가건물|집합건물|재산세|종합부동산세|취득세"
RE_CATEGORY = [
    ("임대차·전세사기", r"임대차|전세|보증금|임대인|임차인|월세|반전세|주택임대|상가건물\s*임대"),
    ("재건축·정비", r"재건축|재개발|정비사업|도시정비|리모델링|정비구역|소규모주택정비|주거환경개선|주거환경정비|정비법"),
    ("청약·분양", r"청약|분양|주택공급|입주자|특별공급|분양가"),
    ("세제", r"취득세|재산세|종합부동산세|종부세|양도소득|지방세|조세특례|감면|과세|부동산\s*세|보유세"),
    ("대출·금융", r"주택담보|주택금융|전세자금|버팀목|디딤돌|보증금\s*반환|대출|보증|이자|상환"),
    ("토지·허가", r"국토계획|용도지역|개발행위|농지|산지|그린벨트|개발제한|수용|보상|지적|공시지가|토지이용|택지|도시계획"),
    ("건축·시설", r"건축|공동주택|집합건물|시설물|리모델링|빈집"),
    ("주택·주거", r"주택|주거|임대주택|주거급여|주거복지"),
]
RE_GENERAL = RE_ANCHOR

PENALTY_RE = re.compile(r"(\d+\s*년\s*이하의\s*징역|\d+\s*년\s*이하의\s*금고|무기\s*징역|징역|금고|"
                        r"\d+\s*만\s*원\s*이하의\s*벌금|벌금|과태료|몰수|추징|양벌규정|"
                        r"자격\s*정지|면허\s*취소|영업\s*정지)")


def law_base_name(bill_name: str) -> str:
    name = re.sub(r"\s*\(대안\)\s*$", "", bill_name or "")
    name = re.sub(r"\s*(일부개정법률안|전부개정법률안|제정법률안|개정법률안|법률안)$", "", name)
    name = re.sub(r"^.{0,20}?의원\s*등\s*\d+인\s*", "", name)
    return name.strip()


def special_law(bill_name: str) -> bool:
    name = bill_name or ""
    if any(re.search(p, name) for p in NON_SPECIAL) and not any(
            re.search(p, name) for p in ("특별법", "특례법", "특별조치법")):
        return False
    return any(re.search(p, name) for p in SPECIAL_PATTERNS)


def re_category(name: str) -> str:
    """부동산 맥락(RE_ANCHOR)이 있을 때만 세부 분야를 준다. 없으면 빈 값."""
    name = name or ""
    if not re.search(RE_ANCHOR, name):
        return ""
    for cat, pat in RE_CATEGORY:
        if re.search(pat, name):
            return cat
    return "기타 부동산"


def law_class(bill_name: str) -> str:
    name = bill_name or ""
    for label, pat in LAW_CLASS:
        if re.search(pat, name):
            return label
    return "일반법"


GOV_BILL = re.compile(r"정부|국무총리|부총리|장관$|청장$|위원장$|처장$|원장$|통계청|경찰청")


def stage_enrich() -> dict:
    govs = load_reference("governments.json").get("governments") or []
    ministers = load_reference("ministers.json")
    committee_ministry = load_reference("committee_ministry.json").get("map") or {}
    conn = db()
    now = datetime.now(KST).isoformat(timespec="seconds")
    rows = conn.execute("SELECT bill_id,bill_name,proposer_kind,proposer,committee,propose_dt,proc_result,"
                        "law_proc_result,prom_dt FROM bills").fetchall()
    cols = {r[1] for r in conn.execute("PRAGMA table_info(bills)")}
    for extra in ("government", "government_after", "ministry", "ministry_basis", "minister",
                  "minister_note", "is_special_law", "is_real_estate", "re_category", "status",
                  "status_note", "effective_dt", "grace_period", "penalty_summary", "law_class"):
        if extra not in cols:
            conn.execute(f"ALTER TABLE bills ADD COLUMN {extra} TEXT")
    payload = []
    for (bid, name, kind, proposer, committee, propose_dt, proc, law_proc, prom_dt) in rows:
        gov = government_at(propose_dt or "", govs)
        gov_after = government_at(prom_dt or "", govs)
        ministry, basis = "", ""
        for key, val in committee_ministry.items():
            if key and committee and key in committee:
                ministry = val
                basis = "committee"
                break
        if not ministry:
            ministry = committee or "소관부처 확인 불가"
            basis = "committee-unmapped" if committee else "none"
        min_entry = minister_at(ministers, ministry, propose_dt or "") if ministry else None
        minister = min_entry.get("name") if min_entry else ""
        note = "" if min_entry else ("장관 재임기록 범위 밖 — 확인 불가" if ministers else "장관 표 없음")
        is_special = 1 if special_law(name or "") else 0
        cat = re_category(name or "")
        is_re = 1 if re.search(RE_ANCHOR, name or "") else 0
        status = ""
        if prom_dt:
            status = "공포·시행"
        elif proc in ("원안가결", "수정가결", "대안가결") or law_proc in ("원안가결", "수정가결", "대안가결"):
            status = "가결·공포 대기"
        elif proc and ("폐기" in proc or "철회" in proc):
            status = "종료(폐기·철회)"
        elif proc:
            status = proc
        else:
            status = "계류"
        payload.append((gov.get("label") if gov else "", gov_after.get("label") if gov_after else "",
                        ministry, basis, minister, note, is_special, is_re, cat, status,
                        law_class(name or ""), bid))
    with conn:
        conn.executemany("""UPDATE bills SET government=?, government_after=?, ministry=?, ministry_basis=?,
            minister=?, minister_note=?, is_special_law=?, is_real_estate=?, re_category=?, status=?,
            law_class=?, fetched_at=? WHERE bill_id=?""",
                         [(a, b, c, d, e, f, g, h, i, j, l, now, k)
                          for a, b, c, d, e, f, g, h, i, j, l, k in payload])
    stats = {
        "at": now,
        "bills": conn.execute("SELECT count(*) FROM bills").fetchone()[0],
        "special_laws": conn.execute("SELECT count(*) FROM bills WHERE is_special_law=1").fetchone()[0],
        "real_estate": conn.execute("SELECT count(*) FROM bills WHERE is_real_estate=1").fetchone()[0],
        "with_prom": conn.execute("SELECT count(*) FROM bills WHERE prom_dt IS NOT NULL AND prom_dt<>''").fetchone()[0],
        "with_minister": conn.execute("SELECT count(*) FROM bills WHERE minister<>''").fetchone()[0],
    }
    set_meta(conn, "enrich", stats)
    conn.close()
    return stats


# ---------------------------------------------------------------- 4) 내보내기
def jdump(path: Path, obj) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")


STATUS_CODE = {"계류": 0, "가결·공포 대기": 1, "공포·시행": 2}


def _compact(row) -> list:
    status = row["status"] or ""
    code = STATUS_CODE.get(status, 3 if ("폐기" in status or "철회" in status or "부결" in status) else 0)
    return [row["bill_no"], row["bill_name"], row["propose_dt"] or "", row["proc_result"] or "",
            row["proc_dt"] or "", row["prom_dt"] or "", row["government"] or "", row["ministry"] or "",
            row["re_category"] or "", 1 if str(row["is_special_law"]) == "1" else 0, code,
            row["prom_law_name"] or "", row["effective_dt"] or ""]


def _cases(prec, law_name: str, limit: int = 3) -> list:
    if prec is None or not law_name:
        return []
    key = "%" + re.sub(r"\s+", "", law_name)[:24] + "%"
    try:
        rows = prec.execute(
            "SELECT case_no, title, court, decided, official_url FROM lawgo_decisions "
            "WHERE replace(title,' ','') LIKE ? OR replace(summary,' ','') LIKE ? "
            "ORDER BY decided DESC LIMIT ?", (key, key, limit)).fetchall()
    except Exception:  # noqa: BLE001
        return []
    return [{"case_no": r[0], "title": r[1], "court": r[2], "decided": r[3], "url": r[4]} for r in rows]


def stage_export() -> dict:
    conn = db()
    conn.row_factory = sqlite3.Row
    now = datetime.now(KST).isoformat(timespec="seconds")
    (DATA / "laws").mkdir(parents=True, exist_ok=True)
    out = {}

    def jdump(path: Path, obj) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(obj, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
        out[str(path.relative_to(DATA))] = path.stat().st_size

    total = conn.execute("SELECT count(*) FROM bills").fetchone()[0]
    ages = [dict(r) for r in conn.execute(
        "SELECT age, count(*) n, sum(is_special_law) special, sum(is_real_estate) re, "
        "sum(case when prom_dt<>'' then 1 else 0 end) promulgated FROM bills GROUP BY age ORDER BY age")]
    govs = [dict(r) for r in conn.execute(
        "SELECT government g, count(*) n, sum(is_real_estate) re, sum(is_special_law) special, "
        "min(propose_dt) first_dt, max(propose_dt) last_dt FROM bills WHERE government<>'' "
        "GROUP BY government ORDER BY min(propose_dt)")]
    ministries = [dict(r) for r in conn.execute(
        "SELECT ministry m, count(*) n, sum(is_real_estate) re, "
        "sum(case when minister<>'' then 1 else 0 end) with_minister FROM bills "
        "GROUP BY ministry ORDER BY n DESC LIMIT 40")]
    cats = [dict(r) for r in conn.execute(
        "SELECT re_category c, count(*) n FROM bills WHERE re_category<>'' GROUP BY re_category ORDER BY n DESC")]
    detail_count = conn.execute(
        "SELECT count(*) FROM bills WHERE statute_summary<>'' OR penalty_summary<>'' OR grace_period<>''").fetchone()[0]

    # --- 알림(최근 120일 발의·가결·공포)
    alert_rows = conn.execute(
        "SELECT * FROM bills WHERE COALESCE(proc_dt, propose_dt) >= date('now','-120 day') "
        "ORDER BY COALESCE(proc_dt, propose_dt) DESC, propose_dt DESC LIMIT 400").fetchall()
    prec = None
    if (DATA / "lawgo_prec.db").exists():
        prec = sqlite3.connect(f"file:{DATA / 'lawgo_prec.db'}?mode=ro", uri=True, timeout=15)

    case_cache: dict[str, tuple] = {}

    def case_lookup(name: str):
        if not name:
            return "", []
        if name in case_cache:
            return case_cache[name]
        if len(case_cache) >= 160 and name not in case_cache:
            return "", []
        cases = _cases(prec, name, 3)
        try:
            key = "%" + re.sub(r"\s+", "", name)[:24] + "%"
            count = str(prec.execute("SELECT count(*) FROM lawgo_decisions WHERE replace(title,' ','') LIKE ? "
                                     "OR replace(summary,' ','') LIKE ?", (key, key)).fetchone()[0]) if prec else ""
        except Exception:  # noqa: BLE001
            count = ""
        case_cache[name] = (count, cases)
        return case_cache[name]

    def detail_obj(r) -> dict:
        name = r["prom_law_name"] or law_base_name(r["bill_name"] or "")
        case_count, cases = case_lookup(name)
        try:
            grace = json.loads(r["grace_period"]) if r["grace_period"] else []
        except Exception:  # noqa: BLE001
            grace = []
        try:
            penalty = json.loads(r["penalty_summary"]) if r["penalty_summary"] else []
        except Exception:  # noqa: BLE001
            penalty = []
        return {"no": r["bill_no"], "age": r["age"], "name": r["bill_name"], "kind": r["bill_kind"],
                "proposer": r["proposer"], "proposer_kind": r["proposer_kind"],
                "committee": r["committee"], "committee_dt": r["committee_dt"],
                "committee_proc_dt": r["committee_proc_dt"], "propose_dt": r["propose_dt"],
                "proc_result": r["proc_result"], "proc_dt": r["proc_dt"], "prom_dt": r["prom_dt"], "vote_total": r["vote_total"], "vote_yes": r["vote_yes"], "vote_no": r["vote_no"], "vote_abs": r["vote_abs"], "member_tcnt": r["member_tcnt"],
                "prom_no": r["prom_no"], "prom_law": r["prom_law_name"], "government": r["government"],
                "government_after": r["government_after"], "ministry": r["ministry"],
                "minister": r["minister"], "minister_note": r["minister_note"], "status": r["status"],
                "effective_dt": r["effective_dt"], "statute_status": r["statute_status"],
                "statute_prom_no": r["statute_prom_no"], "statute_effective_dt": r["statute_effective_dt"],
                "summary": (r["statute_summary"] or "")[:220], "grace": grace[:2], "penalty": penalty[:3],
                "case_count": r["statute_case_count"] or case_count, "cases": cases[:2],
                "is_special_law": str(r["is_special_law"]) == "1", "is_real_estate": str(r["is_real_estate"]) == "1",
                "re_category": r["re_category"], "law_class": r["law_class"], "link": r["link"]}

    alerts = {"schema": "letslaw.new_laws_alerts.v2", "generated_at": now, "count": len(alert_rows),
              "window_days": 120,
              "note": "최근 120일 발의·가결·공포 법안. 시행일·계도기간은 국가법령정보센터 공개 화면의 "
                      "개정문·부칙에서 확인한 값만 채운다.",
              "items": [detail_obj(r) for r in alert_rows]}
    jdump(DATA / "new_laws_alerts.json", alerts)

    # --- 상호 원장: 부동산 (렛츠에셋)
    re_rows = conn.execute(
        "SELECT * FROM bills WHERE is_real_estate=1 ORDER BY COALESCE(NULLIF(prom_dt,''), propose_dt) DESC").fetchall()
    cross = {"schema": "letslaw.cross_real_estate_laws.v2", "generated_at": now, "count": len(re_rows),
             "source": "open.assembly.go.kr TVBPMBILL11/ALLBILL + law.go.kr 공개 법령 화면",
             "definitions": {
                 "timeline": "발의(propose_dt) → 위원회(committee_dt/committee_proc_dt) → 본회의(proc_dt) → 공포(prom_dt) → 시행(effective_dt)",
                 "status": "계류 / 가결·공포 대기 / 공포·시행 / 종료(폐기·철회·부결)",
                 "minister": "제안일 기준 소관부처 장관(위키데이터 재임기간, 범위 밖은 빈 값 + minister_note)",
                 "summary": "국가법령정보센터 제정·개정이유(공포번호가 일치할 때만 해당 법안의 이유)",
             },
             "bills": [detail_obj(r) for r in re_rows]}
    jdump(DATA / "cross_real_estate_laws.json", cross)

    # --- 상호 원장: 뉴스 키워드·벌칙 인덱스
    kw_rows = conn.execute(
        "SELECT bill_name, prom_law_name, re_category, penalty_summary, statute_case_count, prom_dt "
        "FROM bills WHERE is_real_estate=1 OR is_special_law=1").fetchall()
    index: dict[str, dict] = {}
    for r in kw_rows:
        name = (r["prom_law_name"] or law_base_name(r["bill_name"] or "")).strip()
        if not name:
            continue
        ent = index.setdefault(name, {"law": name, "bills": 0, "re_category": r["re_category"] or "",
                                      "penalty_terms": [], "case_count": 0})
        ent["bills"] += 1
        if r["statute_case_count"]:
            try:
                ent["case_count"] = max(ent["case_count"], int(r["statute_case_count"]))
            except Exception:  # noqa: BLE001
                pass
        if r["penalty_summary"]:
            try:
                for p in json.loads(r["penalty_summary"]):
                    for term in PENALTY_RE.findall(p.get("요지") or ""):
                        if term not in ent["penalty_terms"]:
                            ent["penalty_terms"].append(term)
            except Exception:  # noqa: BLE001
                pass
    kws = []
    for name, ent in sorted(index.items(), key=lambda kv: -kv[1]["bills"])[:2500]:
        short = re.sub(r"\s+", "", name)
        kws.append({
            "law": name,
            "bills": ent["bills"],
            "re_category": ent["re_category"],
            "keywords": [name, name.replace(" ", ""), f"{name} 위반", f"{name} 처벌", f"{name} 판결"],
            "penalty_terms": ent["penalty_terms"][:12],
            "case_count": ent["case_count"],
            "case_search": {"table": "lawgo_prec.db:lawgo_decisions", "match": "replace(summary,' ','') LIKE ?",
                            "pattern": f"%{short[:24]}%"},
        })
    jdump(DATA / "law_case_keywords.json", {
        "schema": "letslaw.law_case_keywords.v1", "generated_at": now, "count": len(kws),
        "note": "렛츠뉴스가 법안별 처벌 사례·관련 사건 기사를 자동 수집·매칭할 때 쓰는 키워드·벌칙 인덱스.",
        "laws": kws})

    # --- 화면용
    core_rows = conn.execute(
        "SELECT * FROM bills WHERE is_real_estate=1 OR is_special_law=1 "
        "OR prom_dt >= date('now','-730 day') ORDER BY COALESCE(NULLIF(prom_dt,''), propose_dt) DESC").fetchall()
    jdump(DATA / "laws" / "core.json", {"generated_at": now, "count": len(core_rows),
                                        "fields": ["no", "name", "propose_dt", "proc_result", "proc_dt",
                                                   "prom_dt", "government", "ministry", "re_category",
                                                   "special", "status_code", "prom_law", "effective_dt"],
                                        "rows": [_compact(r) for r in core_rows]})
    for age_row in ages:
        age = age_row["age"]
        rows = conn.execute("SELECT * FROM bills WHERE age=? ORDER BY propose_dt DESC", (age,)).fetchall()
        jdump(DATA / "laws" / f"p{age}.json", {"age": age, "generated_at": now, "count": len(rows),
                                               "rows": [_compact(r) for r in rows]})

    detail_rows = conn.execute(
        "SELECT * FROM bills WHERE (is_real_estate=1 AND prom_dt<>'') "
        "OR (statute_summary<>'' AND prom_dt >= date('now','-2 year')) "
        "OR (is_special_law=1 AND prom_dt >= date('now','-5 year')) "
        "OR (prom_dt >= date('now','-180 day')) "
        "ORDER BY COALESCE(NULLIF(prom_dt,''), propose_dt) DESC LIMIT 4000").fetchall()
    detail = {r["bill_no"]: detail_obj(r) for r in detail_rows}
    jdump(DATA / "laws" / "detail.json", {"generated_at": now, "count": len(detail), "bills": detail})
    # 상세는 10조각으로 나눠 둔다(모달이 3~4MB 파일을 기다리지 않도록).
    shards: dict[str, dict] = {}
    for key, val in detail.items():
        shards.setdefault(str(key)[-1], {})[key] = val
    for digit, bucket in shards.items():
        jdump(DATA / "laws" / "detail" / f"{digit}.json",
              {"generated_at": now, "count": len(bucket), "bills": bucket})

    # 머리 배너용 가벼운 피드(최근 30건)
    jdump(DATA / "laws" / "alerts_light.json", {
        "generated_at": now,
        "count": len(alerts["items"]),
        "items": [{"no": it["no"], "name": it["name"], "propose_dt": it["propose_dt"],
                   "proc_result": it["proc_result"], "proc_dt": it["proc_dt"], "prom_dt": it["prom_dt"],
                   "prom_law": it["prom_law"], "effective_dt": it["effective_dt"],
                   "status": it["status"], "re_category": it["re_category"],
                   "is_special_law": it["is_special_law"]} for it in alerts["items"][:30]]})

    # 첫 화면용 '최근' 목록(빠른 첫 페인트)
    recent_rows = conn.execute(
        "SELECT * FROM bills WHERE COALESCE(prom_dt, proc_dt, propose_dt) >= date('now','-400 day') "
        "ORDER BY COALESCE(NULLIF(prom_dt,''), NULLIF(proc_dt,''), propose_dt) DESC LIMIT 4000").fetchall()
    jdump(DATA / "laws" / "recent.json", {"generated_at": now, "count": len(recent_rows),
                                          "window_days": 400, "rows": [_compact(r) for r in recent_rows]})

    # 첫 화면용 하이라이트(최근 부동산·특별법 + 최근 공포)
    hi_rows = conn.execute(
        "SELECT * FROM bills WHERE (is_real_estate=1 OR is_special_law=1) AND prom_dt<>'' "
        "AND COALESCE(prom_dt, propose_dt) >= date('now','-400 day') "
        "ORDER BY prom_dt DESC LIMIT 80").fetchall()
    jdump(DATA / "laws" / "highlights.json", {"generated_at": now, "count": len(hi_rows),
                                              "bills": [detail_obj(r) for r in hi_rows]})

    summary = {"schema": "letslaw.laws_ledger.summary.v2", "generated_at": now, "bills_total": total,
               "ages": ages, "governments": govs, "ministries": ministries,
               "real_estate_categories": cats, "detail_count": detail_count,
               "digest_laws": len(json.loads((DATA / "statute_digests.json").read_text(encoding="utf-8")))
               if (DATA / "statute_digests.json").exists() else 0,
               "recent_alerts": len(alerts["items"]),
               "sources": ["open.assembly.go.kr TVBPMBILL11 (의안 통합검색)",
                           "open.assembly.go.kr ALLBILL (공포일·공포번호)", "law.go.kr 법령/제정·개정문 공개 화면",
                           "Wikidata 장관 재임기간"]}
    jdump(DATA / "laws_ledger_summary.json", summary)
    set_meta(conn, "export", {"at": now, "files": list(out)})
    conn.close()
    if prec is not None:
        prec.close()
    return {"bills_total": total, "detail": len(detail), "core": len(core_rows), "files": out}


def _digest_index() -> tuple[dict, dict]:
    """법령명 → 요약 레코드. (정확 일치, 공백 제거 이름) 두 가지로 찾는다."""
    path = DATA / "statute_digests.json"
    if not path.exists():
        return {}, {}
    raw = json.loads(path.read_text(encoding="utf-8"))
    exact, loose = {}, {}
    for name, rec in raw.items():
        exact[name] = rec
        loose[re.sub(r"\s+", "", name)] = rec
    return exact, loose


def stage_join() -> dict:
    """법령 요약(시행일·개정이유·계도기간·벌칙)을 법안에 붙인다. 판례 건수는 export 에서 계산한다."""
    exact, loose = _digest_index()
    conn = db()
    cols = {r[1] for r in conn.execute("PRAGMA table_info(bills)")}
    for extra in ("statute_status", "statute_summary", "statute_prom_no", "statute_case_count", "statute_effective_dt"):
        if extra not in cols:
            conn.execute(f"ALTER TABLE bills ADD COLUMN {extra} TEXT")
    now = datetime.now(KST).isoformat(timespec="seconds")
    rows = conn.execute("SELECT bill_id, bill_name, prom_law_name, effective_dt, grace_period, "
                        "penalty_summary, prom_no FROM bills").fetchall()
    updates, matched, effective = [], 0, 0
    for bid, bill_name, prom_law, eff, grace, pen, prom_no in rows:
        name = (prom_law or "").strip() or law_base_name(bill_name or "")
        rec = exact.get(name) or loose.get(re.sub(r"\s+", "", name))
        if not rec:
            continue
        matched += 1
        pen_list = rec.get("penalties") or []
        pen_txt = pen or (json.dumps([{"조": x.get("art_no"), "조문": x.get("title"),
                                       "요지": (x.get("text") or "")[:200]} for x in pen_list[:6]],
                                     ensure_ascii=False) if pen_list else "")
        grace_txt = grace or json.dumps(rec.get("grace_period") or [], ensure_ascii=False)
        law_eff = rec.get("effective_dt") or ""
        own = 1 if (str(rec.get("prom_no") or "") and str(rec.get("prom_no")) == str(prom_no or "")) else 0
        eff_dt = law_eff if own else ""
        if eff_dt:
            effective += 1
        updates.append((eff_dt, rec.get("status") or "", (rec.get("reason_summary") or "")[:400],
                        str(rec.get("prom_no") or ""), law_eff, grace_txt if grace_txt != "[]" else "",
                        pen_txt, bid))
    with conn:
        conn.executemany("""UPDATE bills SET effective_dt=?, statute_status=?, statute_summary=?,
            statute_prom_no=?, statute_effective_dt=?, grace_period=?, penalty_summary=?, fetched_at=?
            WHERE bill_id=?""",
                         [(a, b, c, d, e, f, g, now, h) for a, b, c, d, e, f, g, h in updates])
    stats = {"at": now, "matched_bills": matched, "digests": len(exact), "with_effective": effective}
    set_meta(conn, "join", stats)
    conn.close()
    return stats


def stage_status() -> dict:
    if not DB_PATH.exists():
        return {"exists": False}
    conn = db()
    conn.row_factory = sqlite3.Row
    info = {
        "db_bytes": DB_PATH.stat().st_size,
        "bills": conn.execute("SELECT count(*) FROM bills").fetchone()[0],
        "by_age": [dict(r) for r in conn.execute("SELECT age,count(*) n FROM bills GROUP BY age ORDER BY age")],
        "with_prom": conn.execute("SELECT count(*) FROM bills WHERE prom_dt<>''").fetchone()[0],
        "state": load_state().get("list"),
    }
    conn.close()
    return info


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("stage", choices=["list", "prom", "enrich", "join", "export", "status", "all"])
    ap.add_argument("--ages", default="10-22")
    ap.add_argument("--budget", type=int, default=240)
    ap.add_argument("--limit", type=int)
    ap.add_argument("--workers", type=int, default=24)
    ap.add_argument("--full", action="store_true", help="지난 국회도 전수 다시 조회")
    args = ap.parse_args()
    if args.stage in ("list", "all"):
        ages = []
        for part in args.ages.split(","):
            if "-" in part:
                a, b = part.split("-")
                ages += list(range(int(a), int(b) + 1))
            else:
                ages.append(int(part))
        print(json.dumps(stage_list(ages, args.budget, args.workers, args.full), ensure_ascii=False, indent=1))
    if args.stage in ("prom", "all"):
        print(json.dumps(stage_prom(args.budget, args.limit, args.workers), ensure_ascii=False, indent=1))
    if args.stage in ("enrich", "all"):
        print(json.dumps(stage_enrich(), ensure_ascii=False, indent=1))
    if args.stage in ("join", "all"):
        print(json.dumps(stage_join(), ensure_ascii=False, indent=1))
    if args.stage in ("export", "all"):
        print(json.dumps(stage_export(), ensure_ascii=False, indent=1))
    if args.stage == "status":
        print(json.dumps(stage_status(), ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
