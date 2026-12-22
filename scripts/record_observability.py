#!/usr/bin/env python3
"""Collect Korean legal feeds (National Assembly + Law.go.kr archive) and UK reference feed, then publish run-level evidence."""
from __future__ import annotations

import hashlib
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from urllib.request import Request, urlopen
from xml.etree import ElementTree

sys.path.insert(0, str(Path(__file__).resolve().parent))
from case_extract import is_criminal  # noqa: E402
from check_topics import mismatches  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"


def collect_uk_feed() -> tuple[list[dict], bytes]:
    source_url = "https://www.legislation.gov.uk/ukpga/data.feed"
    request = Request(source_url, headers={"Accept": "application/atom+xml", "User-Agent": "LetsLaw observability"})
    with urlopen(request, timeout=30) as response:
        xml_bytes = response.read()
    root = ElementTree.fromstring(xml_bytes)
    ns = {"atom": "http://www.w3.org/2005/Atom"}
    records = [
        {
            "id": entry.findtext("atom:id", default="", namespaces=ns),
            "title": entry.findtext("atom:title", default="", namespaces=ns),
            "updated": entry.findtext("atom:updated", default="", namespaces=ns),
        }
        for entry in root.findall("atom:entry", ns)
    ]
    records = [r for r in records if r["id"] and r["title"]]
    raw = {"source": "legislation.gov.uk", "source_url": source_url, "observed_at": datetime.now(timezone.utc).isoformat(), "records": records}
    raw_bytes = json.dumps(raw, ensure_ascii=False, sort_keys=True).encode("utf-8")
    raw_path = DATA / "raw" / "uk_legislation_feed.json"
    raw_path.parent.mkdir(parents=True, exist_ok=True)
    raw_path.write_bytes(raw_bytes + b"\n")
    return records, raw_bytes


def measure_quality(data: Path) -> dict:
    """화면에 나가는 파일을 직접 열어 잘못된 표기를 센다(RULE #75: 고정값 금지)."""
    issues = {"civil_with_crime_words": 0, "civil_with_sentence": 0, "empty_headline": 0, "unreadable_file": 0}
    checked = 0
    for path in sorted((data / "analysis" / "detail").glob("*.json")):
        try:
            cases = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            issues["unreadable_file"] += 1
            continue
        for case in cases.values():
            checked += 1
            head = case.get("hl") or ""
            if not head:
                issues["empty_headline"] += 1
            if case.get("case_no") and not is_criminal(case["case_no"]):
                # 사건명·법원 요지에 원래 들어 있는 말은 오류가 아니다. 덧붙인 말만 센다.
                title = case.get("title") or ""
                if any(w in head and w not in title for w in ("혐의", "피고인")):
                    issues["civil_with_crime_words"] += 1
                if case.get("years"):
                    issues["civil_with_sentence"] += 1
    return {"checked": checked, "issues": issues, "total": sum(issues.values())}


def main():
    now = datetime.now(timezone.utc)
    uk_records = []
    uk_hash = ""
    try:
        uk_records, uk_bytes = collect_uk_feed()
        uk_hash = hashlib.sha256(uk_bytes).hexdigest()
    except Exception as e:
        print(f"[warn] UK legislation feed failed: {e}")

    bills_path = DATA / "korean_bills_live.json"
    lawgo_path = DATA / "korean_lawgo_live.json"
    prec_path = DATA / "precedents_db.json"

    bills_data = json.loads(bills_path.read_text(encoding="utf-8")) if bills_path.exists() else {}
    lawgo_data = json.loads(lawgo_path.read_text(encoding="utf-8")) if lawgo_path.exists() else {}
    prec_data = json.loads(prec_path.read_text(encoding="utf-8")) if prec_path.exists() else {}

    bills_count = int(bills_data.get("count") or 0)
    recent_sync = lawgo_data.get("recent_synced_counts") or {}
    lawgo_recent_total = sum(int(recent_sync.get(k) or 0) for k in ("prec", "detc", "expc"))
    lawgo_archive_total = int((lawgo_data.get("archive_totals") or {}).get("total") or 0)
    curated_count = int((prec_data.get("counts") or {}).get("curated_seed") or 0)

    assembly_attempt = bills_data.get("last_attempt") or {}
    bills_received = int(assembly_attempt.get("received") or 0)
    assembly_ok = assembly_attempt.get("status") in {"mirrored", "unchanged"}
    external_fetched = lawgo_recent_total + len(uk_records)
    published_total = len(prec_data.get("cases") or []) + bills_count + len(lawgo_data.get("interpretations_recent") or []) + len(lawgo_data.get("constitutional_recent") or [])

    out = DATA / "observability" / "latest.json"
    prev_external = None
    if out.exists():
        try:
            prev_counts = json.loads(out.read_text(encoding="utf-8")).get("counts") or {}
            prev_external = prev_counts.get("external_fetched", prev_counts.get("records"))
        except (OSError, json.JSONDecodeError):
            pass
    increment = max(0, external_fetched - int(prev_external)) if isinstance(prev_external, (int, float)) else 0

    quality = measure_quality(DATA)
    outdated = mismatches(DATA)          # 개정으로 낡은 상황 안내
    quality["issues"]["topic_law_mismatch"] = len(outdated)
    quality["total"] += len(outdated)
    for line in outdated:
        print(f"::warning::상황 안내 확인 필요 — {line}")
    published = bills_path.exists() and lawgo_path.exists() and published_total > 0

    payload = {
        "schema": "lets_observability_v1",
        "run_id": f"law-{now.strftime('%Y%m%dT%H%M%SZ')}",
        "observed_at": now.isoformat(),
        "service_id": "law",
        "source": "open.assembly.go.kr(news:politicians) + law.go.kr(news:legal) + legislation.gov.uk",
        "stages": {
            "collect": {
                "status": "success" if assembly_ok and lawgo_recent_total else "partial",
                "ok": external_fetched,
                "external_fetched": external_fetched,
                "ledger_verified": curated_count,
                "artifact": True,
            },
            "analyze": {
                "status": "success" if lawgo_recent_total else "not_started",
                "ok": lawgo_recent_total + bills_count,
                "detail": "Domain classification & FTS5 SQLite index",
            },
            "quality": {
                "status": "not_started" if not quality["checked"] else "partial" if quality["total"] else "success",
                "quality_issue_count": quality["total"],
                "checked": quality["checked"],
                "issues": quality["issues"],
                "topic_law_mismatch": outdated,
                "detail": "판례 상세 파일을 열어 센 표기 오류(민사·행정에 붙은 혐의·피고인·형량, 빈 제목, 깨진 파일)",
            },
            "publish": {"status": "success" if published else "partial", "artifact": published},
        },
        "counts": {
            "records": external_fetched,
            "external_fetched": external_fetched,
            "assembly_bills_live": 0,
            "assembly_archive_verified": bills_received,
            "assembly_bills_changed": int(assembly_attempt.get("changed") or 0),
            "assembly_latest_propose_dt": (bills_data.get("meta") or {}).get("latest_propose_dt"),
            "assembly_bills_retained": bills_count,
            "assembly_attempt_status": assembly_attempt.get("status"),
            "lawgo_recent_synced": lawgo_recent_total,
            "lawgo_archive_total": lawgo_archive_total,
            "uk_feed_records": len(uk_records),
            "curated_seed": curated_count,
            "published_total": published_total,
            "increment": increment,
        },
        "artifacts": {
            "raw_uk": uk_hash,
            "bills_live": hashlib.sha256(bills_path.read_bytes()).hexdigest() if bills_path.exists() else "",
            "lawgo_live": hashlib.sha256(lawgo_path.read_bytes()).hexdigest() if lawgo_path.exists() else "",
        },
        "note": "Korean National Assembly 22nd bills mirrored from NewsBoard & law.go.kr 2024-2026 official archive separated from curated seed; UK legislation feed retained as auxiliary reference.",
    }
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Law observability recorded: external_fetched={external_fetched}, archive_total={lawgo_archive_total}, curated_seed={curated_count}")


if __name__ == "__main__":
    main()
