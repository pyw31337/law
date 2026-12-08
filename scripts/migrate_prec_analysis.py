#!/usr/bin/env python3
"""scripts/migrate_prec_analysis.py — prec_analysis.db(1회성) → data/analysis/rec 샤드.

SQLite BLOB 한 파일은 판례 2만 건에서 100MB(GitHub 파일 제한)에 닿는다.
그래서 저장을 1,000건 단위 JSON 샤드로 옮겼다. 이 스크립트는 옛 DB 를 한 번 옮기고 지운다.
"""
from __future__ import annotations

import json
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))
import case_store  # noqa: E402

DB = ROOT / "data" / "prec_analysis.db"


def main() -> int:
    if not DB.exists():
        print("옮길 DB 가 없습니다.")
        return 0
    conn = sqlite3.connect(DB)
    rows = conn.execute("SELECT id, payload FROM prec_analysis").fetchall()
    conn.close()
    w = case_store.Writer()
    n = 0
    for ident, payload in rows:
        try:
            rec = json.loads(payload)
        except json.JSONDecodeError:
            continue
        seq = ident.split(":", 1)[-1]
        rec["id"] = ident
        w.add(seq, rec)
        n += 1
    blocks = w.flush()
    print(f"옮김 {n}건 · 샤드 {blocks}개")
    for suffix in ("", "-journal", "-wal", "-shm"):
        p = Path(str(DB) + suffix)
        if p.exists():
            p.unlink()
    print("prec_analysis.db 삭제(샤드로 대체)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
