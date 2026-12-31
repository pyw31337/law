#!/usr/bin/env python3
"""렛츠로(law) 일일 갭 보강 배치 (매일 04:00 KST).

- lets/data/gap-queue/by-owner/law.json 에서 미해결 법령·판례 요청을 읽는다.
- LAW_OC 환경변수(GitHub Secrets)를 사용해 법제처 OPEN API(lawSearch.do)에서
  상위 N건(기본 30건)을 조회·검증하고 data/ledger_gap_additions.json 에 추가한다.
- 갭 큐 파일이 없거나 비어 있으면 0건으로 정상 종료한다. 비밀 값은 절대 출력하지 않는다.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

KST = timezone(timedelta(hours=9))
ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
GAP_QUEUE_URL = "https://pyw31337.github.io/lets-sdk/data/gap-queue/by-owner/law.json"
ADDITIONS_PATH = DATA / "ledger_gap_additions.json"

HEADERS = {
    "User-Agent": "Mozilla/5.0 (LetsLaw GapFill/1.0; +https://pyw31337.github.io/law/)",
    "Referer": "https://pyw31337.github.io/",
    "Origin": "https://pyw31337.github.io",
}


def fetch_json(url: str, timeout: int = 12) -> Any:
    req = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        if resp.status != 200:
            return None
        return json.loads(resp.read().decode("utf-8", errors="replace"))


def load_additions() -> dict[str, Any]:
    if ADDITIONS_PATH.exists():
        try:
            doc = json.loads(ADDITIONS_PATH.read_text(encoding="utf-8"))
            for k in ("statute", "precedent", "bill"):
                doc.setdefault(k, [])
            return doc
        except Exception:
            pass
    return {"schema": "lets.law_gap_additions.v1", "updated_at": "", "statute": [], "precedent": [], "bill": []}


def lookup_lawgo_statute(oc: str, name: str) -> dict[str, Any] | None:
    q = urllib.parse.quote(name)
    url = f"https://www.law.go.kr/DRF/lawSearch.do?OC={urllib.parse.quote(oc)}&target=law&type=JSON&display=5&query={q}"
    try:
        data = fetch_json(url)
    except Exception:
        return None
    if not isinstance(data, dict):
        return None
    laws = (data.get("LawSearch") or {}).get("law")
    if isinstance(laws, dict):
        laws = [laws]
    if not isinstance(laws, list):
        return None
    target_norm = name.replace(" ", "").lower()
    for row in laws:
        lname = str(row.get("법령명한글") or "").strip()
        lid = str(row.get("법령ID") or "").strip()
        if lid.isdigit() and lname and lname.replace(" ", "").lower() == target_norm:
            return {
                "id": lid.zfill(6),
                "name": lname,
                "description": str(row.get("소관부처명") or "").strip(),
            }
    return None


def lookup_lawgo_precedent(oc: str, query: str) -> dict[str, Any] | None:
    q = urllib.parse.quote(query)
    url = f"https://www.law.go.kr/DRF/lawSearch.do?OC={urllib.parse.quote(oc)}&target=prec&type=JSON&display=5&query={q}"
    try:
        data = fetch_json(url)
    except Exception:
        return None
    if not isinstance(data, dict):
        return None
    precs = (data.get("PrecSearch") or {}).get("prec")
    if isinstance(precs, dict):
        precs = [precs]
    if not isinstance(precs, list):
        return None
    for row in precs:
        pid = str(row.get("판례일련번호") or "").strip()
        cno = str(row.get("사건번호") or "").strip()
        dt = str(row.get("선고일자") or "").strip()
        m_y = re.search(r"(\d{4})", dt)
        if pid.isdigit() and cno and m_y:
            court = str(row.get("법원명") or "").strip()
            title = str(row.get("사건명") or "").strip()[:80]
            return {"id": pid, "t": "prec", "y": m_y.group(1), "name": cno, "description": f"{court} {title}".strip()}
    return None


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=30, help="Max unresolved items to query per daily run")
    ap.add_argument("--queue-url", default=GAP_QUEUE_URL)
    ap.add_argument("--skip-rebuild", action="store_true")
    args = ap.parse_args()

    now = datetime.now(KST)
    try:
        queue_doc = fetch_json(args.queue_url)
    except Exception:
        queue_doc = None

    items = (queue_doc or {}).get("items") if isinstance(queue_doc, dict) else []
    if not items:
        print(json.dumps({"status": "empty_queue", "added": 0}, ensure_ascii=False))
        return 0

    oc = (os.environ.get("LAW_OC") or os.environ.get("LETSLAW_OC") or "").strip()
    if not oc:
        print(json.dumps({"status": "oc_not_configured", "queued": len(items), "added": 0}, ensure_ascii=False))
        return 0

    additions = load_additions()
    existing_st = {x.get("id") for x in additions["statute"]}
    existing_pr = {x.get("id") for x in additions["precedent"]}
    added = 0

    for it in items[: args.limit]:
        kind = str(it.get("entity_kind") or "").strip()
        name = str(it.get("name") or "").strip()
        if not name:
            continue
        if kind == "statute":
            found = lookup_lawgo_statute(oc, name)
            if found and found["id"] not in existing_st:
                additions["statute"].append(found)
                existing_st.add(found["id"])
                added += 1
        elif kind == "precedent":
            found = lookup_lawgo_precedent(oc, name)
            if found and found["id"] not in existing_pr:
                additions["precedent"].append(found)
                existing_pr.add(found["id"])
                added += 1
        time.sleep(0.35)

    if added > 0:
        additions["updated_at"] = now.isoformat(timespec="seconds")
        ADDITIONS_PATH.write_text(json.dumps(additions, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        if not args.skip_rebuild:
            subprocess.run([sys.executable, str(ROOT / "scripts" / "build_law_ledger.py")], check=True)

    print(json.dumps({"status": "ok", "queued": len(items), "added": added}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
