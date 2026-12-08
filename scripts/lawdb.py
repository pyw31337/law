#!/usr/bin/env python3
"""
scripts/lawdb.py
렛츠로 원장 DB 파일 배치 — 판례(prec) 원장은 별도 파일로 나눈다.

GitHub 은 한 파일이 100MB 를 넘으면 푸시를 거부한다. 판례를 국가법령정보 OPEN API 카탈로그
전체(2026-12 기준 176,078건)까지 채우면 statutes_master.db 가 100MB 를 넘기므로, 판례만
`data/lawgo_prec.db` 로 분리해 두 파일을 모두 한도 아래에 둔다.

- 두 파일은 같은 테이블 모양(lawgo_decisions)을 쓴다. 한 파일 안의 조회는 그대로 하고,
  판례와 다른 자료를 함께 세거나 정렬할 때는 `attach_prec()` 로 붙여 `precdb.lawgo_decisions` 를 읽는다.
- RULE #75: 여기서도 건수는 언제나 실제 SELECT count(*) 로 센다.
"""
from __future__ import annotations

import sqlite3
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
MAIN_DB = DATA / "statutes_master.db"
PREC_DB = DATA / "lawgo_prec.db"

# 판례만 분리한다(건수가 가장 많고, 다른 유형은 각 3~4만 건 규모).
PREC_KINDS = ("prec",)

SCHEMA = """CREATE TABLE IF NOT EXISTS lawgo_decisions (
    id TEXT PRIMARY KEY, kind TEXT, case_no TEXT, title TEXT, court TEXT,
    decided TEXT, summary TEXT, official_url TEXT)"""


def db_path(target: str | None = None) -> Path:
    """대상 유형이 저장되는 DB 파일. prec 만 별도 파일, 나머지는 원장 본체."""
    return PREC_DB if (target or "") in PREC_KINDS else MAIN_DB


def ensure_schema(conn: sqlite3.Connection) -> None:
    """lawgo_decisions 와 보조 열·인덱스를 보장한다(멱등)."""
    conn.execute(SCHEMA)
    cols = {row[1] for row in conn.execute("PRAGMA table_info(lawgo_decisions)")}
    for name, ddl in (("cat", "TEXT"), ("src", "TEXT"), ("refs", "TEXT"), ("detail", "INTEGER DEFAULT 0")):
        if name not in cols:
            conn.execute(f"ALTER TABLE lawgo_decisions ADD COLUMN {name} {ddl}")
    conn.execute("CREATE INDEX IF NOT EXISTS lawgo_decisions_kind_date ON lawgo_decisions(kind, decided)")
    conn.execute("CREATE INDEX IF NOT EXISTS lawgo_decisions_case_no ON lawgo_decisions(case_no)")
    conn.commit()


def connect(target: str | None = None) -> sqlite3.Connection:
    """대상 유형이 저장되는 파일에 연결하고 스키마를 보장한다."""
    path = db_path(target)
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path)
    ensure_schema(conn)
    return conn


def attach_prec(conn: sqlite3.Connection) -> bool:
    """판례 원장 파일이 있으면 `precdb` 로 붙인다. 붙였으면 True."""
    if not PREC_DB.exists():
        return False
    attached = {row[1] for row in conn.execute("PRAGMA database_list")}
    if "precdb" in attached:
        return True
    conn.execute("ATTACH DATABASE ? AS precdb", (str(PREC_DB),))
    return True


def all_rows_sql(conn: sqlite3.Connection) -> str:
    """판례·나머지를 한 번에 읽는 SELECT. 판례 파일이 없으면 본체만 읽는다."""
    base = "SELECT id, kind, case_no, title, court, decided, summary, cat FROM lawgo_decisions"
    if attach_prec(conn):
        return f"{base} UNION ALL SELECT id, kind, case_no, title, court, decided, summary, cat FROM precdb.lawgo_decisions"
    return base


def count_by_kind(conn: sqlite3.Connection) -> dict[str, int]:
    """유형별 실측 건수(두 파일 합산)."""
    counts: dict[str, int] = {}
    for kind, n in conn.execute("SELECT kind, count(*) FROM lawgo_decisions GROUP BY kind"):
        counts[kind] = counts.get(kind, 0) + n
    if attach_prec(conn):
        for kind, n in conn.execute("SELECT kind, count(*) FROM precdb.lawgo_decisions GROUP BY kind"):
            counts[kind] = counts.get(kind, 0) + n
    return counts
