#!/usr/bin/env python3
"""scripts/publish_extra.py — legal 브랜치의 위원회 결정·조세·해양심판·행정규칙·자치법규·별표서식을 배포본에 합친다.

  python3 scripts/publish_extra.py <legal/v1 경로>

여기서는 manifest 에 유형별·연도별 건수만 적는다. 자료 자체는 이어서 만드는 검색 색인(build_search_lookup.py)에 한 번만 싣고
목록 화면도 그 색인을 읽는다(같은 내용을 두 벌 올리면 사이트 한도 1GB 를 넘긴다). main 에는 커밋하지 않는다.
원장이 없으면 아무것도 바꾸지 않고, 화면은 해당 탭을 숨긴다.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE / "legal")]
from extra import DOC_LINK, TARGETS, load  # noqa: E402
from publish_statutes import DATA, SITE_LIMIT, category  # noqa: E402

KINDS = ("comm", "spec", "rule", "ordin", "form")      # 사이트 용량이 모자라면 뒤에서부터 빠진다
SOURCE = {"comm": "법제처 위원회 결정문", "spec": "조세심판원·해양안전심판원 재결례", "rule": "법제처 행정규칙",
          "ordin": "법제처 자치법규", "form": "법제처 별표·서식"}
DOC_BYTES = 250                 # 검색 색인에서 자료 한 건이 차지하는 크기(2026-12-22 실측). 요지가 있으면 TEXT_BYTES 를 더한다
TEXT_BYTES = 450


def rows(root: Path):
    """(유형, seq, 제목, 번호, 날짜, 기관, 분야, 요지). seq = '<대상>-<일련번호>[-<원문 화면 번호>]'"""
    for target, spec in TARGETS.items():
        folder = root / "extra" / target
        listed: dict[str, list] = {}
        for path in sorted((folder / "list").glob("*.json.gz")):
            listed.update(load(path))
        if spec[0] == "form":
            for seq, (title, no, day, org, file, parent) in listed.items():
                if file and not re.search(r"삭\s*제\s*(<|\[|\(|$)", title):
                    yield "form", f"{target}-{seq}-{file}", title, no, day, org, category(parent, org), parent
            continue
        if target in ("admrul", "ordin"):                     # 규칙마다 가장 최근 현행본 하나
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
    years: dict[str, dict[str, int]] = {k: {} for k in KINDS}
    need = dict.fromkeys(KINDS, 0)
    for row in rows(root):
        year = row[4][:4] or "0000"
        years[row[0]][year] = years[row[0]].get(year, 0) + 1
        need[row[0]] += DOC_BYTES + (TEXT_BYTES if row[7] and row[0] != "form" else 0)
    size += (DOC_BYTES + TEXT_BYTES // 2) * manifest.get("sum_lawgo", 0)            # 아직 만들지 않은 기존 자료의 색인 몫
    done = {}
    for kind in KINDS:
        count = sum(years[kind].values())
        if not count:
            continue
        if size + need[kind] > SITE_LIMIT:
            print(f"::warning::사이트 용량 한도 때문에 {SOURCE[kind]} {count}건을 싣지 못했습니다")
            continue
        size += need[kind]
        manifest["years"][kind] = years[kind]
        manifest["sources"][kind] = SOURCE[kind]
        done[kind] = manifest["totals"][kind] = count
    if done:
        search = json.loads((web / "search" / "index.json").read_text(encoding="utf-8"))
        search["total"] += sum(done.values())
        for path, value in ((web / "manifest.json", manifest), (web / "search" / "index.json", search)):
            path.write_text(json.dumps(value, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")
    return {**done, "site_mb": round(size / 1e6)}


if __name__ == "__main__":
    print(json.dumps(merge(Path(sys.argv[1])), ensure_ascii=False))
