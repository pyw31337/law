#!/usr/bin/env python3
"""scripts/publish_statutes.py — legal 브랜치의 나머지 현행 법령을 배포본에 합친다.

  python3 scripts/publish_statutes.py <legal/v1 경로>

핵심 법령(약 110개)은 main 에 커밋돼 있고, 나머지 수천 개는 배포할 때만 합친다. 저장소에 커밋하지 않으므로
main 이 커지지 않는다. 원장이 없거나 깨졌으면 아무것도 바꾸지 않고 끝나, 핵심 법령만으로 배포된다.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import law_names  # noqa: E402
from law_taxonomy import _RULES, classify  # noqa: E402

DATA = Path(__file__).resolve().parents[1] / "data"
SITE_LIMIT = 900_000_000        # GitHub Pages 사이트 한도(1GB)에 닿기 전에 멈춘다
# 빌드·수집에만 쓰고 화면은 읽지 않는 파일. pages.yml 이 배포본에서만 지우므로(저장소에는 그대로) 용량에도 넣지 않는다
BUILD_ONLY = ("lawgo_prec.db", "statutes_master.db", "laws_ledger.db.gz", "cross_real_estate_laws.json")
# 이름에 단서가 없는 법령은 소관부처로 분야를 정한다(RULE #77)
MINISTRY = (("고용노동", "노동·산업안전"), ("국토교통", "민사·부동산"), ("법무부", "형사·반부패"), ("경찰", "형사·반부패"),
            ("보건복지", "복지·보건"), ("교육부", "복지·보건"), ("식품의약품", "복지·보건"), ("성평등", "복지·보건"),
            ("질병관리", "복지·보건"), ("과학기술정보", "IT·지식재산"), ("지식재산", "IT·지식재산"), ("개인정보", "IT·지식재산"),
            ("선거관리", "헌법·선거"), ("헌법재판소", "헌법·선거"), ("국회", "헌법·선거"))


def site_size(data: Path) -> int:
    return sum(p.stat().st_size for p in data.rglob("*") if p.is_file() and p.name not in BUILD_ONLY)


def category(name: str, ministry: str) -> str:
    known = law_names.CATEGORY.get(law_names.key(name))
    if known:
        return known
    if any(p.search(name) for p in _RULES.values()):
        return classify(name)
    return next((c for k, c in MINISTRY if k in ministry), "행정·조세")


def merge(root: Path, data: Path = DATA) -> dict:
    web = data / "archive"
    rows = json.loads((web / "statutes.json").read_text(encoding="utf-8"))
    index = json.loads((root / "statutes" / "index.json").read_text(encoding="utf-8"))
    have = {r[0] for r in rows}
    size = site_size(data)
    added, articles, skipped = [], 0, 0
    for path in sorted((root / "statutes").glob("[0-9]*.json")):
        d = json.loads(path.read_text(encoding="utf-8"))
        if d["id"] in have or not d.get("articles"):
            continue
        out = {"id": d["id"], "name": d["name"], "enforced": d["enforced"], "ministry": d["ministry"],
               "type": d["type"], "count": len(d["articles"]), "articles": d["articles"]}
        soon = (index.get("upcoming") or {}).get(d["id"]) or []
        if soon:
            out["upcoming"] = [u["enforced"] for u in soon]
        raw = json.dumps(out, ensure_ascii=False, separators=(",", ":")).encode()
        if size + len(raw) > SITE_LIMIT:
            skipped += 1
            continue
        (web / "law" / f"{d['id']}.json").write_bytes(raw)
        size += len(raw)
        articles += out["count"]
        # 여덟 번째 값 1 = 배포 때 합친 법령(조문 제목 색인에는 넣지 않는다)
        added.append([d["id"], d["name"], out["count"], d["enforced"], d["ministry"], d["type"],
                      category(d["name"], d["ministry"]), 1])
    rows += sorted(added, key=lambda r: r[1])
    manifest = json.loads((web / "manifest.json").read_text(encoding="utf-8"))
    manifest["totals"]["statutes"] = len(rows)
    manifest["totals"]["articles"] += articles
    for name, value in (("statutes.json", rows), ("manifest.json", manifest)):     # 파일을 다 쓴 뒤 목록을 바꾼다
        (web / name).write_text(json.dumps(value, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")
    if skipped:
        print(f"::warning::사이트 용량 한도 때문에 법령 {skipped}개를 싣지 못했습니다")
    return {"added": len(added), "statutes": len(rows), "articles": manifest["totals"]["articles"],
            "site_mb": round(size / 1e6), "skipped": skipped}


if __name__ == "__main__":
    print(json.dumps(merge(Path(sys.argv[1])), ensure_ascii=False))
