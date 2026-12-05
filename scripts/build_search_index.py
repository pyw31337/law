#!/usr/bin/env python3
"""수집 데이터 정규화 + 프런트엔드 검색 색인 생성.

1) korean_lawgo_live.json / korean_bills_live.json 의 분야를 law_taxonomy 로 재분류한다.
2) precedents_db.json 을 curated_guides.json(편집 요약) + 최신 실수집 판례로 다시 만든다.
   (뉴스보드 등 다른 서비스가 cases / precedents 키를 그대로 읽으므로 스키마는 유지)
3) data/search_index.json : 판례·헌재·법령해석·의안·편집가이드 통합 검색 색인을 만든다.

외부 호출 없이 이미 받은 파일만 다루므로 몇 번을 돌려도 결과가 같다(멱등).
"""
from __future__ import annotations

import json
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from law_taxonomy import CATEGORIES, classify  # noqa: E402

KST = timezone(timedelta(hours=9))
DATA = Path(__file__).resolve().parents[1] / "data"
SNIPPET = 220


def load(name: str, default):
    p = DATA / name
    if not p.exists():
        return default
    return json.loads(p.read_text(encoding="utf-8"))


def save(name: str, payload) -> None:
    (DATA / name).write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def snippet(text: str) -> str:
    text = re.sub(r"\s+", " ", text or "").strip()
    return text if len(text) <= SNIPPET else text[:SNIPPET].rstrip() + "…"


def lawgo_search_url(case_number: str) -> str:
    num = re.sub(r"^(대법원|헌법재판소)\s*", "", case_number or "").split(" ")[0]
    return f"https://www.law.go.kr/LSW/precSc.do?query={num}" if num else "https://www.law.go.kr/"


def main() -> None:
    now = datetime.now(KST).isoformat(timespec="seconds")
    lawgo = load("korean_lawgo_live.json", {})
    bills_doc = load("korean_bills_live.json", {})
    curated = load("curated_guides.json", {"precedents": [], "roadmaps": []})

    precs = lawgo.get("precedents_recent") or []
    detcs = lawgo.get("constitutional_recent") or []
    expcs = lawgo.get("interpretations_recent") or []
    bills = bills_doc.get("bills") or []

    for p in precs:
        p["category"] = classify(p.get("case_name", ""), " ".join(p.get("key_statutes") or []),
                                 p.get("holding", ""), p.get("case_type", ""))
        if p.get("presiding_judge") in ("재판부", "관여", ""):
            p.pop("presiding_judge", None)
    for d in detcs:
        d["category"] = classify(d.get("case_name", ""), default="헌법·선거")
    for e in expcs:
        e["domain"] = classify(e.get("title", ""), body=e.get("summary", ""), default="행정·조세")
    for b in bills:
        b["domain"] = classify(b.get("bill_name", ""), committee=b.get("committee", ""), default="행정·조세")

    if lawgo:
        save("korean_lawgo_live.json", lawgo)
    if bills_doc:
        save("korean_bills_live.json", bills_doc)

    curated_rows = []
    for c in curated.get("precedents") or []:
        row = dict(c)
        row["provenance"] = "curated_seed"
        row["urn"] = f"urn:law:curated:{c['id']}"
        row["holding"] = c.get("summary", "")
        row["official_url"] = lawgo_search_url(c.get("case_number", ""))
        curated_rows.append(row)

    prec_db = load("precedents_db.json", {})
    counts = dict(prec_db.get("counts") or {})
    counts["curated_seed"] = len(curated_rows)
    prec_db.update({
        "status": "LIVE_AND_CURATED",
        "updated_at": now,
        "counts": counts,
        "total_cases": len(curated_rows) + min(len(precs), 60),
        "cases": curated_rows + precs[:60],
        "precedents": curated_rows,
    })
    save("precedents_db.json", prec_db)

    items = []
    for p in precs:
        items.append({"t": "prec", "id": p["id"], "title": p.get("case_name", ""), "no": p.get("case_number", ""),
                      "date": p.get("judgment_date", ""), "org": p.get("court", ""), "cat": p["category"],
                      "url": p.get("official_url", ""), "snip": snippet(p.get("holding", ""))})
    for d in detcs:
        items.append({"t": "detc", "id": d["id"], "title": d.get("case_name", ""), "no": d.get("case_number", ""),
                      "date": d.get("judgment_date", ""), "org": "헌법재판소", "cat": d["category"],
                      "url": d.get("official_url", ""), "snip": ""})
    for e in expcs:
        items.append({"t": "expc", "id": e["id"], "title": e.get("title", ""), "no": e.get("case_no", ""),
                      "date": e.get("reply_date", ""), "org": e.get("requester", ""), "cat": e["domain"],
                      "url": e.get("official_url", ""), "snip": snippet(e.get("summary", ""))})
    for b in bills:
        items.append({"t": "bill", "id": b["id"], "title": b.get("bill_name", ""), "no": b.get("bill_no", ""),
                      "date": b.get("propose_dt", ""), "org": b.get("committee", ""), "cat": b["domain"],
                      "url": b.get("detail_link", ""), "snip": f"{b.get('proposer', '')} · {b.get('proc_result', '')}",
                      "status": b.get("proc_result", "")})
    for c in curated_rows:
        items.append({"t": "guide", "id": c["id"], "title": c["case_name"], "no": c.get("case_number", ""),
                      "date": "", "org": c.get("court", ""), "cat": c["category"], "url": c["official_url"],
                      "snip": snippet(c.get("summary", "")), "verification": c.get("verification", "unverified")})

    by_type: dict[str, int] = {}
    by_cat: dict[str, int] = {c: 0 for c in CATEGORIES}
    for it in items:
        by_type[it["t"]] = by_type.get(it["t"], 0) + 1
        by_cat[it["cat"]] = by_cat.get(it["cat"], 0) + 1

    save("search_index.json", {
        "schema": "letslaw.search_index.v1",
        "generated_at": now,
        "categories": CATEGORIES,
        "counts": {"total": len(items), "by_type": by_type, "by_category": by_cat},
        "archive_totals": lawgo.get("archive_totals") or {},
        "archive_updated_at": lawgo.get("archive_updated_at"),
        "items": items,
    })
    print(f"[OK] search_index items={len(items)} by_type={by_type}")


if __name__ == "__main__":
    main()
