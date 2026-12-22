#!/usr/bin/env python3
"""
scripts/ingest_legal_archive.py
렛츠로 공식 아카이브(pyw31337/law:legal, legal/v1)에서 행정심판례(decc)를 포함한
법제처 자료를 SQLite 로 적재한다.

- 기존 collect_korean_law_live.py 는 prec/detc/expc 만 적재했다. 행정심판례(decc)는
  아카이브에 6,251건이 이미 있었지만 화면·색인에 연결되지 않았다.
- 로컬에 아카이브 사본이 있으면 LETSLAW_LEGAL_ROOT 로 읽고, 없으면 raw.githubusercontent.com 에서 받는다.
- 중간에 끊겨도 다시 실행하면 이어서 반영된다(멱등 upsert).
"""
from __future__ import annotations

import gzip
import html
import io
import json
import os
import re
import sqlite3
import sys
import urllib.error
import urllib.request
from datetime import datetime, timezone, timedelta
from pathlib import Path

KST = timezone(timedelta(hours=9))
ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
DB = DATA / "statutes_master.db"
ARCHIVE_URL = "https://raw.githubusercontent.com/pyw31337/law/legal/legal/v1"
ARCHIVE_ROOT = Path(os.environ["LETSLAW_LEGAL_ROOT"]) if os.environ.get("LETSLAW_LEGAL_ROOT") else None

sys.path.insert(0, str(Path(__file__).resolve().parent))
from law_taxonomy import classify  # noqa: E402


def clean(value, limit: int | None = None) -> str:
    if not value:
        return ""
    s = html.unescape(str(value))
    s = re.sub(r"<br\s*/?>", " ", s, flags=re.IGNORECASE)
    s = re.sub(r"<[^>]+>", " ", s)
    s = re.sub(r"[ \t\u00a0]+", " ", s)
    s = re.sub(r"\s*\n\s*", " ", s).strip()
    return s[:limit] if limit else s


def archive_json(relative: str):
    if ARCHIVE_ROOT is not None:
        path = ARCHIVE_ROOT / relative
        if path.suffix == ".gz":
            with gzip.open(path, "rt", encoding="utf-8") as fh:
                return json.load(fh)
        return json.loads(path.read_text(encoding="utf-8"))
    url = f"{ARCHIVE_URL}/{relative}"
    req = urllib.request.Request(url, headers={"User-Agent": "LetsLaw/4.0 (+https://pyw31337.github.io/law/)"})
    with urllib.request.urlopen(req, timeout=180) as resp:
        raw = resp.read()
    if relative.endswith(".gz"):
        raw = gzip.decompress(raw)
    return json.loads(raw.decode("utf-8"))


def ensure_schema(conn: sqlite3.Connection) -> None:
    conn.execute("""CREATE TABLE IF NOT EXISTS lawgo_decisions (
        id TEXT PRIMARY KEY, kind TEXT, case_no TEXT, title TEXT, court TEXT,
        decided TEXT, summary TEXT, official_url TEXT)""")
    cols = {row[1] for row in conn.execute("PRAGMA table_info(lawgo_decisions)")}
    for name, ddl in (("cat", "TEXT"), ("src", "TEXT"), ("refs", "TEXT"), ("detail", "INTEGER DEFAULT 0")):
        if name not in cols:
            conn.execute(f"ALTER TABLE lawgo_decisions ADD COLUMN {name} {ddl}")
    conn.execute("CREATE INDEX IF NOT EXISTS lawgo_decisions_kind_date ON lawgo_decisions(kind, decided)")
    conn.commit()


def decc_rows() -> list:
    """행정심판 원장. 0000 은 연도를 나누기 전에 모은 묶음, 나머지는 의결 연도별 묶음이다."""
    if ARCHIVE_ROOT is not None:
        names = sorted(p.name for p in (ARCHIVE_ROOT / "lawgo" / "decc").glob("*.json.gz"))
        return [r for n in names for r in archive_json(f"lawgo/decc/{n}")]
    rows = archive_json("lawgo/decc/0000.json.gz")
    for year in range(datetime.now(KST).year, 1984, -1):
        try:
            rows += archive_json(f"lawgo/decc/{year}.json.gz")
        except urllib.error.HTTPError as exc:
            if exc.code != 404:
                raise
    return rows


def ingest_decc(conn: sqlite3.Connection) -> dict:
    rows = decc_rows()
    inserted = updated = 0
    for item in rows:
        m = item.get("meta") or {}
        s = item.get("summary") or {}
        seq = str(m.get("행정심판재결례일련번호") or str(item.get("id", "")).split(":")[-1]).strip()
        if not seq:
            continue
        ident = f"decc:{seq}"
        title = clean(m.get("사건명") or s.get("사건명") or "", 300)
        case_no = clean(m.get("사건번호") or "", 80)
        court = clean(m.get("재결청") or s.get("재결청") or "행정심판위원회", 60)
        decided = str(m.get("의결일자") or "").strip()
        if re.fullmatch(r"\d{8}", decided):
            decided = f"{decided[:4]}.{decided[4:6]}.{decided[6:]}"
        summary = clean(s.get("재결요지") or s.get("주문") or "", 1200)
        refs = clean(s.get("청구취지") or "", 300)
        url = f"https://www.law.go.kr/LSW/deccInfoP.do?deccSeq={seq}"
        cur = conn.execute("SELECT summary FROM lawgo_decisions WHERE id=?", (ident,)).fetchone()
        if cur is None:
            conn.execute(
                "INSERT INTO lawgo_decisions (id, kind, case_no, title, court, decided, summary, official_url,"
                " cat, src, refs, detail) VALUES (?,?,?,?,?,?,?,?,?,?,?,1)",
                (ident, "decc", case_no, title, court, decided, summary, url,
                 classify(title, body=summary, default="행정·조세"), "archive", refs),
            )
            inserted += 1
        else:
            conn.execute(
                "UPDATE lawgo_decisions SET summary=CASE WHEN length(?)>length(COALESCE(summary,'')) THEN ? ELSE summary END,"
                " cat=COALESCE(NULLIF(cat,''),?), refs=COALESCE(NULLIF(?,''),refs), detail=1,"
                " title=CASE WHEN length(?)>length(COALESCE(title,'')) THEN ? ELSE title END WHERE id=?",
                (summary, summary, classify(title, body=summary, default="행정·조세"), refs,
                 title, title, ident),
            )
            updated += 1
    conn.commit()
    total = conn.execute("SELECT count(*) FROM lawgo_decisions WHERE kind='decc'").fetchone()[0]
    return {"inserted": inserted, "updated": updated, "in_db": total, "archive_rows": len(rows)}


def main() -> int:
    with sqlite3.connect(DB) as conn:
        ensure_schema(conn)
        result = ingest_decc(conn)
        stats = {k: conn.execute("SELECT count(*) FROM lawgo_decisions WHERE kind=?", (k,)).fetchone()[0]
                 for k in ("prec", "detc", "expc", "decc")}
    now = datetime.now(KST).isoformat(timespec="seconds")
    (DATA / "lawgo_archive_sync.json").write_text(json.dumps({
        "schema": "letslaw.archive_sync.v2", "updated_at": now, "decisions_in_db": stats, "decc": result,
    }, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"decisions_in_db": stats, "decc": result}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
