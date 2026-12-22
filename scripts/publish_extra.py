#!/usr/bin/env python3
"""scripts/publish_extra.py — legal 브랜치의 위원회 결정·조세·해양심판·행정규칙 목록을 배포본에 합친다.

  python3 scripts/publish_extra.py <legal/v1 경로>

data/archive/type/<comm|spec|rule>/<연도>.json 과 manifest 의 건수를 만든다. main 에는 커밋하지 않는다.
원장이 없으면 아무것도 바꾸지 않고, 화면은 해당 탭을 숨긴다.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE / "legal")]
from extra import DOC_LINK, TARGETS, load  # noqa: E402
from publish_statutes import DATA, SITE_LIMIT, category  # noqa: E402

KINDS = ("comm", "spec", "rule")
SOURCE = {"comm": "법제처 위원회 결정문", "spec": "조세심판원·해양안전심판원 재결례", "rule": "법제처 행정규칙"}
SEARCH_ROOM = 160_000_000       # 뒤이어 만들 검색 색인 몫을 남긴다


def rows(root: Path):
    """(유형, seq, 제목, 번호, 날짜, 기관, 분야, 요지). seq = '<대상>-<일련번호>[-<원문 화면 번호>]'"""
    for target, spec in TARGETS.items():
        folder = root / "extra" / target
        listed: dict[str, list] = {}
        for path in sorted((folder / "list").glob("*.json.gz")):
            listed.update(load(path))
        if target == "admrul":                     # 규칙마다 가장 최근 현행본 하나
            newest: dict[str, str] = {}
            for seq in sorted(listed, key=lambda s: (listed[s][2], int(s))):
                if listed[seq][5] == "현행":
                    newest[listed[seq][4]] = seq
            listed = {s: listed[s] for s in newest.values()}
        links = load(folder / "links.json.gz")
        texts: dict[str, str] = {}
        for path in (folder / "text").glob("*.json.gz"):
            texts.update(load(path))
        for seq, rec in listed.items():
            if not rec[0] or (target in DOC_LINK and seq not in links):      # 원문으로 이을 수 없는 것은 아직 싣지 않는다
                continue
            key = f"{target}-{seq}" + (f"-{links[seq]}" if seq in links else "")
            yield (spec[0], key, rec[0], rec[1], rec[2], rec[3], spec[2] or category(rec[0], rec[3]), texts.get(seq, ""))


def merge(root: Path, data: Path = DATA) -> dict:
    web = data / "archive"
    manifest = json.loads((web / "manifest.json").read_text(encoding="utf-8"))
    size = sum(p.stat().st_size for p in data.rglob("*") if p.is_file())
    years: dict[str, dict[str, list]] = {k: {} for k in KINDS}
    for kind, seq, title, no, day, org, cat, text in rows(root):
        years[kind].setdefault(day[:4] or "0000", []).append([seq, title, no, day, org, cat, text[:110]])
    done = {}
    for kind in KINDS:
        files = {}
        for year, recs in years[kind].items():
            recs.sort(key=lambda r: r[3], reverse=True)
            files[year] = json.dumps(recs, ensure_ascii=False, separators=(",", ":")).encode()
        need = sum(map(len, files.values()))
        if not files:
            continue
        if size + need > SITE_LIMIT - SEARCH_ROOM:
            print(f"::warning::사이트 용량 한도 때문에 {SOURCE[kind]} 목록을 싣지 못했습니다")
            continue
        folder = web / "type" / kind
        folder.mkdir(parents=True, exist_ok=True)
        for year, raw in files.items():
            (folder / f"{year}.json").write_bytes(raw)
        size += need
        manifest["years"][kind] = {y: len(r) for y, r in years[kind].items()}
        done[kind] = manifest["totals"][kind] = sum(manifest["years"][kind].values())
        manifest["sources"][kind] = SOURCE[kind]
    if done:
        search = json.loads((web / "search" / "index.json").read_text(encoding="utf-8"))
        search["total"] += sum(done.values())
        for path, value in ((web / "manifest.json", manifest), (web / "search" / "index.json", search)):
            path.write_text(json.dumps(value, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")
    return {**done, "site_mb": round(size / 1e6)}


if __name__ == "__main__":
    print(json.dumps(merge(Path(sys.argv[1])), ensure_ascii=False))
