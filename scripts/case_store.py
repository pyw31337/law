#!/usr/bin/env python3
"""scripts/case_store.py — 판례 분석 레코드 저장소 (RULE #78).

JSON 한 덩어리(SQLite BLOB)는 2만 건을 넘으면 100MB 파일 제한에 닿는다.
그래서 판례 일련번호 1,000개 단위로 쪼갠 `data/analysis/rec/<블록>.json` 에 저장한다.

- 블록 = 판례일련번호 // 1000 → 파일 하나가 2MB 안팎으로 유지된다
- 한 번에 여러 건을 모아 upsert 하고, 바뀐 블록만 다시 쓴다
- 원문(text)은 저장소에 넣지 않는다(저장소 밖 law-raw, 구조화 결과만 커밋)
"""
from __future__ import annotations

import json
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REC_DIR = ROOT / "data" / "analysis" / "rec"


def block_of(seq: str | int) -> str:
    s = str(seq)
    return str(int(s) // 1000) if s.isdigit() else "x"


def load_block(block: str) -> dict:
    path = REC_DIR / f"{block}.json"
    if not path.exists():
        return {}
    try:
        return json.loads(path.read_text(encoding="utf-8")).get("records", {})
    except (OSError, json.JSONDecodeError):
        return {}


def load_all() -> dict[str, dict]:
    out: dict[str, dict] = {}
    if not REC_DIR.exists():
        return out
    for path in sorted(REC_DIR.glob("*.json")):
        try:
            out.update(json.loads(path.read_text(encoding="utf-8")).get("records", {}))
        except (OSError, json.JSONDecodeError):
            continue
    return out


def seen_ids() -> set[str]:
    return {r["id"] for r in load_all().values() if r.get("id")}


class Writer:
    """여러 건을 모았다가 블록별로 한 번에 쓴다."""

    def __init__(self) -> None:
        self.pending: dict[str, dict] = {}
        self._loaded: dict[str, dict] = {}

    def add(self, seq: str, record: dict) -> None:
        block = block_of(seq)
        if block not in self._loaded:
            self._loaded[block] = load_block(block)
        self._loaded[block][seq] = record
        self.pending[block] = self._loaded[block]

    def flush(self) -> int:
        REC_DIR.mkdir(parents=True, exist_ok=True)
        n = 0
        for block, records in self.pending.items():
            path = REC_DIR / f"{block}.json"
            tmp = path.with_suffix(".json.tmp")
            tmp.write_text(json.dumps({"schema": "letslaw.analysis.rec.v1", "records": records},
                                      ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
            os.replace(tmp, path)
            n += 1
        self.pending.clear()
        return n
