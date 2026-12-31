#!/usr/bin/env python3
"""렛츠로(law) 정적 원장 인덱스(ledger/index.json) · 256-버킷 이름 샤드 · 보험약관 갭 큐 생성기.

- statute: data/archive/statutes.json (+ data/ledger_gap_additions.json)
- precedent: data/lawgo_prec.db (lawgo_decisions) (+ data/ledger_gap_additions.json)
- bill: data/archive/bills.json + data/laws/core.json (+ data/ledger_gap_additions.json)
- missing-queue: data/insurance_disputes_db.json 에서 보험사·약관 시나리오 키워드를 추출해
  insu 정적 샤드 미해결 항목을 data/missing-queue.json 으로 기록한다.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sqlite3
import sys
import unicodedata
import urllib.request
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

KST = timezone(timedelta(hours=9))
ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"

INSU_INSURERS = [
    "삼성화재", "현대해상", "DB손해보험", "KB손해보험", "메리츠화재", "흥국화재",
    "롯데손해보험", "한화손해보험", "농협손해보험", "MG손해보험", "하나손해보험",
    "삼성생명", "한화생명", "교보생명", "신한라이프", "동양생명", "미래에셋생명",
    "ABL생명", "AIA생명", "메트라이프", "라이나생명", "처브라이프", "흥국생명", "KDB생명",
]

INSU_SCENES = [
    "실손의료비", "실손보험", "암보험", "뇌혈관", "심장질환", "일상생활배상책임",
    "자동차보험", "운전자보험", "치매보험", "간편심사보험", "상해보험", "치아보험",
    "화재보험", "고지의무", "면책", "후유장해", "장해분류표", "약관해석",
]


def search_text(value: str) -> str:
    s = unicodedata.normalize("NFKC", str(value or "")).lower().strip()
    return " ".join(s.split())


def standardize_missing_item(item: dict[str, Any]) -> dict[str, Any]:
    """lets.missing_queue.v1 표준 형식으로 누락 항목을 발행한다."""
    result = dict(item)
    ext = dict(result.get("ext") or {})
    reason = result.get("reason") or "not_found"
    if reason not in ("not_found", "ambiguous", "stale", "invalid"):
        ext.setdefault("cause", reason)
        reason = "not_found"
    allowed = {
        "id", "name", "entity_kind", "owner", "source_service", "context_url",
        "context_snippet", "count", "status", "reason", "first_seen", "last_seen",
        "raw_id", "candidates", "ext",
    }
    for key in list(result):
        if key not in allowed:
            ext.setdefault(key, result[key])
            del result[key]
    whitespace = re.compile("[\t\n\u000b\f\r \u00a0\u1680\u2000-\u200a\u2028\u2029\u202f\u205f\u3000\ufeff]+")
    normalized = unicodedata.normalize("NFKC", str(result["name"])).lower()
    normalized = whitespace.sub(" ", normalized).strip(" ")
    kind = str(result["entity_kind"])
    if kind == "metro_station" and len(normalized) > 1 and normalized.endswith("역"):
        normalized = normalized[:-1].strip(" ")
    key_text = f"{result['source_service']}|{kind}|{normalized}"
    result["id"] = hashlib.sha1(key_text.encode("utf-8")).hexdigest()[:12]
    result["status"] = "open"
    result["reason"] = reason
    if reason == "ambiguous":
        result.setdefault("candidates", [])
    result["ext"] = ext
    ordered = {"id": result.pop("id")}
    ordered.update(result)
    return ordered


def shard_of(value: str) -> str:
    s = search_text(value)
    h = 0
    for ch in s:
        h = (h * 31 + ord(ch)) % 256
    return f"{h:02x}"


def load_gap_additions(path: Path) -> dict[str, list[dict[str, Any]]]:
    if not path.exists():
        return {"statute": [], "precedent": [], "bill": []}
    try:
        doc = json.loads(path.read_text(encoding="utf-8"))
        return {
            "statute": list(doc.get("statute") or []),
            "precedent": list(doc.get("precedent") or []),
            "bill": list(doc.get("bill") or []),
        }
    except Exception:
        return {"statute": [], "precedent": [], "bill": []}


def add_entry(buckets: dict[str, dict[str, list[dict[str, Any]]]], key_raw: str, entry: dict[str, Any], cap: int = 10) -> None:
    k = search_text(key_raw)
    if not k:
        return
    sh = shard_of(k)
    arr = buckets[sh][k]
    if any(x.get("id") == entry.get("id") and x.get("t") == entry.get("t") for x in arr):
        return
    if len(arr) < cap:
        arr.append(entry)


def build_statute_shards(additions: list[dict[str, Any]]) -> tuple[dict[str, dict[str, list[dict[str, Any]]]], int]:
    buckets: dict[str, dict[str, list[dict[str, Any]]]] = {f"{i:02x}": defaultdict(list) for i in range(256)}
    seen_ids: set[str] = set()
    p = DATA / "archive" / "statutes.json"
    if p.exists():
        rows = json.loads(p.read_text(encoding="utf-8"))
        for r in rows:
            if not isinstance(r, list) or len(r) < 2:
                continue
            sid = str(r[0]).strip().zfill(6)
            name = str(r[1]).strip()
            if not sid.isdigit() or not name:
                continue
            seen_ids.add(sid)
            desc = " · ".join(str(x) for x in (r[4] if len(r) > 4 else "", r[6] if len(r) > 6 else "") if x)
            entry = {"id": sid, "name": name, "description": desc}
            add_entry(buckets, name, entry)
            compact = name.replace(" ", "")
            if compact != name:
                add_entry(buckets, compact, entry)
    for it in additions:
        sid = str(it.get("id") or "").strip().zfill(6)
        name = str(it.get("name") or "").strip()
        if sid.isdigit() and name:
            seen_ids.add(sid)
            entry = {"id": sid, "name": name, "description": str(it.get("description") or "")}
            add_entry(buckets, name, entry)
            compact = name.replace(" ", "")
            if compact != name:
                add_entry(buckets, compact, entry)
    return buckets, len(seen_ids)


def build_precedent_shards(additions: list[dict[str, Any]]) -> tuple[dict[str, dict[str, list[dict[str, Any]]]], int]:
    buckets: dict[str, dict[str, list[dict[str, Any]]]] = {f"{i:02x}": defaultdict(list) for i in range(256)}
    count = 0
    db_path = DATA / "lawgo_prec.db"
    if db_path.exists():
        con = sqlite3.connect(str(db_path))
        cur = con.execute("SELECT id, kind, case_no, title, court, decided FROM lawgo_decisions")
        for row_id, kind, case_no, title, court, decided in cur:
            raw_id = str(row_id or "")
            if ":" in raw_id:
                t_part, num_id = raw_id.split(":", 1)
            else:
                t_part, num_id = str(kind or "prec"), raw_id
            if t_part not in ("prec", "detc", "expc", "decc") or not num_id.isdigit():
                continue
            m_y = re.search(r"(\d{4})", str(decided or ""))
            if not m_y:
                continue
            y = m_y.group(1)
            cno = str(case_no or "").strip()
            crt = str(court or "").strip()
            ttl = str(title or "").strip()[:80]
            if not cno:
                continue
            count += 1
            entry = {"id": num_id, "t": t_part, "y": y, "name": cno}
            add_entry(buckets, cno, entry, cap=5)
        con.close()
    for it in additions:
        num_id = str(it.get("id") or "").strip()
        t_part = str(it.get("t") or "prec").strip()
        y = str(it.get("y") or "").strip()
        name = str(it.get("name") or "").strip()
        if num_id.isdigit() and t_part in ("prec", "detc", "expc", "decc") and re.fullmatch(r"\d{4}", y) and name:
            count += 1
            entry = {"id": num_id, "t": t_part, "y": y, "name": name, "description": str(it.get("description") or "")}
            add_entry(buckets, name, entry, cap=8)
    return buckets, count


def build_bill_shards(additions: list[dict[str, Any]]) -> tuple[dict[str, dict[str, list[dict[str, Any]]]], int]:
    buckets: dict[str, dict[str, list[dict[str, Any]]]] = {f"{i:02x}": defaultdict(list) for i in range(256)}
    seen_ids: set[str] = set()

    def register(bid: str, name: str, desc: str) -> None:
        if not bid.isdigit() or not name:
            return
        seen_ids.add(bid)
        entry = {"id": bid, "name": name, "description": desc}
        add_entry(buckets, bid, entry, cap=5)
        add_entry(buckets, name, entry, cap=8)

    bills_arch = DATA / "archive" / "bills.json"
    if bills_arch.exists():
        for r in json.loads(bills_arch.read_text(encoding="utf-8")):
            if isinstance(r, list) and len(r) >= 2:
                desc = " · ".join(str(x) for x in (r[2] if len(r) > 2 else "", r[6] if len(r) > 6 else "") if x)
                register(str(r[0]).strip(), str(r[1]).strip(), desc)

    core_path = DATA / "laws" / "core.json"
    if core_path.exists():
        core = json.loads(core_path.read_text(encoding="utf-8"))
        for r in core.get("rows", []):
            if isinstance(r, list) and len(r) >= 2:
                desc = str(r[2]) if len(r) > 2 and r[2] else ""
                register(str(r[0]).strip(), str(r[1]).strip(), desc)

    for it in additions:
        register(str(it.get("id") or "").strip(), str(it.get("name") or "").strip(), str(it.get("description") or ""))

    return buckets, len(seen_ids)


def write_shards(base_dir: Path, kind: str, buckets: dict[str, dict[str, list[dict[str, Any]]]]) -> int:
    target = base_dir / "name-shards" / kind
    target.mkdir(parents=True, exist_ok=True)
    keys_total = 0
    for hex_id, mapping in buckets.items():
        clean = {k: v for k, v in sorted(mapping.items())}
        keys_total += len(clean)
        (target / f"{hex_id}.json").write_text(
            json.dumps(clean, ensure_ascii=False, separators=(",", ":")),
            encoding="utf-8",
        )
    return keys_total


def check_insu_index_live() -> bool:
    try:
        req = urllib.request.Request("https://pyw31337.github.io/insu/ledger/index.json", headers={"User-Agent": "LetsLaw-Ledger/1.0"})
        with urllib.request.urlopen(req, timeout=5) as r:
            return r.status == 200
    except Exception:
        return False


def build_missing_queue(now: datetime, check_remote: bool = True) -> dict[str, Any]:
    """보험 분쟁 사례(insurance_disputes_db.json)에서 보험사·약관 키워드를 추출해 미해결 큐를 만든다."""
    insu_live = check_insu_index_live() if check_remote else False
    counts: dict[tuple[str, str], dict[str, Any]] = {}
    today = now.strftime("%Y-%m-%d")

    db_path = DATA / "insurance_disputes_db.json"
    if db_path.exists():
        doc = json.loads(db_path.read_text(encoding="utf-8"))
        for c in doc.get("cases", []):
            text = " ".join([
                str(c.get("title") or ""),
                str(c.get("category") or ""),
                str(c.get("insurer") or ""),
                " ".join(str(t) for t in (c.get("tags") or [])),
            ])
            cid = str(c.get("id") or "")
            ctx_url = f"https://pyw31337.github.io/law/disputes.html#{cid}" if cid else "https://pyw31337.github.io/law/disputes.html"
            snippet = str(c.get("title") or "")[:120]

            for ins in INSU_INSURERS:
                if ins in text:
                    key = ("insu_insurer", ins)
                    row = counts.get(key)
                    if row is None:
                        counts[key] = {
                            "name": ins, "entity_kind": "insu_insurer", "owner": "insu",
                            "source_service": "law", "context_url": ctx_url,
                            "context_snippet": snippet, "count": 1,
                            "reason": "not_found",
                            "ext": {} if insu_live else {"cause": "owner_shard_unavailable"},
                            "first_seen": today, "last_seen": today,
                        }
                    else:
                        row["count"] += 1

            for sc in INSU_SCENES:
                if sc in text:
                    key = ("insu_scene", sc)
                    row = counts.get(key)
                    if row is None:
                        counts[key] = {
                            "name": sc, "entity_kind": "insu_scene", "owner": "insu",
                            "source_service": "law", "context_url": ctx_url,
                            "context_snippet": snippet, "count": 1,
                            "reason": "not_found",
                            "ext": {} if insu_live else {"cause": "owner_shard_unavailable"},
                            "first_seen": today, "last_seen": today,
                        }
                    else:
                        row["count"] += 1

    items = [standardize_missing_item(item) for item in sorted(counts.values(), key=lambda x: (-x["count"], x["name"]))]
    return {
        "schema": "lets.missing_queue.v1",
        "service": "law",
        "updated_at": now.isoformat(timespec="seconds"),
        "insu_ledger_reachable": insu_live,
        "items": items,
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(ROOT / "ledger"), help="Output directory for ledger/index.json and name-shards/")
    ap.add_argument("--missing-out", default=str(DATA / "missing-queue.json"), help="Output path for data/missing-queue.json")
    ap.add_argument("--offline", action="store_true", help="Skip remote check for insu ledger index")
    args = ap.parse_args()

    now = datetime.now(KST)
    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    additions = load_gap_additions(DATA / "ledger_gap_additions.json")

    st_buckets, st_count = build_statute_shards(additions["statute"])
    pr_buckets, pr_count = build_precedent_shards(additions["precedent"])
    bi_buckets, bi_count = build_bill_shards(additions["bill"])

    st_keys = write_shards(out_dir, "statute", st_buckets)
    pr_keys = write_shards(out_dir, "precedent", pr_buckets)
    bi_keys = write_shards(out_dir, "bill", bi_buckets)

    index_doc = {
        "schema": "lets.ledger_index.v1",
        "owner": "law",
        "updated_at": now.isoformat(timespec="seconds"),
        "hash_rule": "NFKC -> lowercase -> collapse whitespace; h = (h * 31 + codePoint) % 256; 2-digit lowercase hex",
        "kinds": {
            "statute": {
                "count": st_count,
                "indexed_keys": st_keys,
                "buckets": 256,
                "shard_template": "ledger/name-shards/statute/{shard}.json",
                "landing_template": "law/statutes.html?law={id}",
            },
            "precedent": {
                "count": pr_count,
                "indexed_keys": pr_keys,
                "buckets": 256,
                "shard_template": "ledger/name-shards/precedent/{shard}.json",
                "landing_template": "law/cases.html?t={t}&id={id}&y={y}",
            },
            "bill": {
                "count": bi_count,
                "indexed_keys": bi_keys,
                "buckets": 256,
                "shard_template": "ledger/name-shards/bill/{shard}.json",
                "landing_template": "law/bills.html?no={id}",
            },
        },
    }
    (out_dir / "index.json").write_text(json.dumps(index_doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    mq_doc = build_missing_queue(now, check_remote=not args.offline)
    Path(args.missing_out).write_text(json.dumps(mq_doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    print(json.dumps({
        "statute": {"count": st_count, "keys": st_keys},
        "precedent": {"count": pr_count, "keys": pr_keys},
        "bill": {"count": bi_count, "keys": bi_keys},
        "missing_queue_items": len(mq_doc["items"]),
    }, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
