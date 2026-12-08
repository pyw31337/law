#!/usr/bin/env python3
"""scripts/refresh_case_headlines.py — 저장된 판결문 원문으로 사건 헤드라인 재료를 다시 계산한다.

판결문 원문은 저장소 밖(`$LETSLAW_RAW_DIR`, 기본 <repo>/../law-raw)에 있고, 추출 규칙을
고쳤을 때 전체 재수집 없이 `hl`(헤드라인 재료)만 다시 만들기 위한 도구다.

- `data/analysis/rec/*.json` 의 레코드 중 원문이 있는 것만 다시 계산한다.
- `--missing` 을 주면 `hl` 이 없는 레코드만 처리한다(이어 돌리기).
- `--max-seconds` 로 한 번에 처리할 시간을 제한해 끊어 돌릴 수 있다(진행 상황은 그대로 저장).
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))
import case_headline  # noqa: E402
import case_store  # noqa: E402


def raw_paths() -> dict[str, Path]:
    import os
    raw = Path(os.environ.get("LETSLAW_RAW_DIR") or (ROOT.parent.parent / "law-raw"))
    out: dict[str, Path] = {}
    if not raw.exists():
        return out
    for folder in sorted([p for p in raw.glob("*") if p.is_dir()], reverse=True):
        for path in folder.glob("*.txt"):
            out.setdefault(path.stem, path)
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--missing", action="store_true", help="hl 이 없는 레코드만")
    ap.add_argument("--max-seconds", type=float, default=240)
    ap.add_argument("--limit", type=int, default=0)
    args = ap.parse_args()

    paths = raw_paths()
    if not paths:
        print("[headline] 원문 디렉터리가 비어 있습니다")
        return 1
    writer = case_store.Writer()
    started = time.time()
    done = skipped = 0
    pending_blocks: dict[str, dict] = {}

    for block_file in sorted(case_store.REC_DIR.glob("*.json")):
        block = block_file.stem
        records = case_store.load_block(block)
        changed = False
        for seq, rec in records.items():
            if args.missing and rec.get("hl"):
                continue
            path = paths.get(seq)
            if not path:
                skipped += 1
                continue
            try:
                text = path.read_text(encoding="utf-8")
            except OSError:
                skipped += 1
                continue
            rec["hl"] = case_headline.record_parts(text, rec)
            done += 1
            changed = True
            if args.limit and done >= args.limit:
                break
            if time.time() - started > args.max_seconds:
                break
        if changed:
            pending_blocks[block] = records
            writer.pending[block] = records
            writer._loaded[block] = records
            writer.flush()
        if (args.limit and done >= args.limit) or time.time() - started > args.max_seconds:
            break

    print(json.dumps({"updated": done, "no_raw": skipped, "seconds": round(time.time() - started, 1)},
                     ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
