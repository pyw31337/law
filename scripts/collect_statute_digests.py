#!/usr/bin/env python3
"""법령 요약·시행일·계도기간 수집기 (국가법령정보센터 공개 화면).

법제처 OPEN API(DRF)는 인증키(OC)가 없으면 호출이 막혀 있어(실측: '필수입력요소 검증 실패'),
같은 내용을 공개 화면에서 읽는다. 이 페이지들은 인증 없이 열린다.

  법령 본문 페이지  https://www.law.go.kr/법령/<법령명>
    → [시행 YYYY. M. D.] [법률 제NNNN호, YYYY. M. D., 개정구분]  · lsiSeq
  제정·개정문        https://www.law.go.kr/LSW/lsRvsDocInfoR.do?lsiSeq=<번호>
    → 【제정·개정이유】(일상 문장 요약의 근거) 와 개정문 말미의 부칙(시행일·경과조치)

산출: data/statute_digests.json
  { law_name: { lsi_seq, header, effective_dt, promulgation_dt, prom_no, revision,
                reason_summary, reason_text, supplementary, grace_period, status,
                penalties[], fetched_at } }

사용: python3 scripts/collect_statute_digests.py --limit 1200 --workers 10
      python3 scripts/collect_statute_digests.py --names "주택임대차보호법,민법"
"""
from __future__ import annotations

import argparse
import html
import json
import re
import sqlite3
import threading
import time
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path

KST = timezone(timedelta(hours=9))
ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
OUT = DATA / "statute_digests.json"
UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 LetsLaw/4.0"
_lock = threading.Lock()


def fetch(url: str, timeout: int = 25) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read().decode("utf-8", "replace")


def text_of(fragment: str) -> str:
    s = re.sub(r"<script.*?</script>", " ", fragment, flags=re.S | re.I)
    s = re.sub(r"<style.*?</style>", " ", s, flags=re.S | re.I)
    s = re.sub(r"<br\s*/?>", "\n", s, flags=re.I)
    s = re.sub(r"</p>|</div>", "\n", s, flags=re.I)
    s = re.sub(r"<[^>]+>", " ", s)
    s = html.unescape(s)
    lines = [re.sub(r"[ \t]+", " ", line).strip() for line in s.split("\n")]
    return "\n".join(line for line in lines if line)


DATE = r"(\d{4})\.\s*(\d{1,2})\.\s*(\d{1,2})"


def to_iso(y, m, d) -> str:
    return f"{int(y):04d}-{int(m):02d}-{int(d):02d}"


def parse_law_page(body: str) -> dict:
    info = {}
    seq = re.search(r"lsiSeq[^0-9]{0,20}(\d{5,7})", body)
    if seq:
        info["lsi_seq"] = seq.group(1)
    plain = text_of(body)
    header = re.search(r"\[(시행|폐지)\s*" + DATE + r"\.?\]\s*\[([^\]]{3,120})\]", plain)
    if header:
        info["status"] = "현행" if header.group(1) == "시행" else "폐지"
        info["effective_dt"] = to_iso(header.group(2), header.group(3), header.group(4))
        meta = header.group(5)
        info["header"] = header.group(0)
        m = re.match(r"(법률|대통령령|총리령|부령|조약|헌법)\s*제(\d+)호,\s*" + DATE + r"\.?,?\s*(.*)",
                     meta)
        if m:
            info["law_kind"] = m.group(1)
            info["prom_no"] = m.group(2)
            info["promulgation_dt"] = to_iso(m.group(3), m.group(4), m.group(5))
            info["revision"] = m.group(6).strip(" ,")
    return info


def parse_revision_doc(body: str) -> dict:
    plain = text_of(body)
    out = {}
    reason = ""
    m = re.search(r"【제정·개정이유】(.*?)(?:<법제처 제공>|【제정·개정문】)", plain, re.S)
    if m:
        reason = re.sub(r"제정·개정문보기|전체 제정·개정이유보기|◇\s*개정이유 및 주요내용", " ", m.group(1))
        reason = re.sub(r"\s+", " ", reason).strip()
    out["reason_text"] = reason[:4000]
    if reason:
        clean = re.sub(r"^\[?[^\]]{0,12}\]?\s*◇?\s*개정이유\s*", "", reason).strip()
        parts = [x.strip() for x in re.split(r"(?<=[.다])\s", clean) if x.strip()]
        out["reason_summary"] = " ".join(parts[:2])[:400]
    add = ""
    m = re.search(r"부\s*칙(.*)$", plain, re.S)
    if m:
        add = re.sub(r"\s+", " ", m.group(1)).strip()[:3000]
    out["supplementary"] = add
    grace = []
    for src in (add, reason):
        if not src:
            continue
        for s in re.split(r"(?<=[.다])\s", src):
            if re.search(r"계도기간|유예기간|경과조치|시행일부터\s*\d+|종전의\s*규정", s):
                grace.append(s.strip()[:300])
    out["grace_period"] = list(dict.fromkeys(grace))[:5]
    return out


PENALTY_ART = re.compile(r"(벌칙|과태료|양벌규정)")


def penalties_from_db(law_name: str) -> list:
    """로컬 조문 DB(statutes_master.db)에 있는 법령이면 벌칙 조문을 뽑는다."""
    db = DATA / "statutes_master.db"
    if not db.exists():
        return []
    try:
        conn = sqlite3.connect(f"file:{db}?mode=ro", uri=True, timeout=10)
        rows = conn.execute(
            "SELECT art_no, art_title, content FROM articles WHERE law_name=? AND "
            "(art_title LIKE '%벌칙%' OR art_title LIKE '%과태료%' OR art_title LIKE '%양벌%' "
            " OR content LIKE '%년 이하의 징역%' OR content LIKE '%년 이하의 금고%' "
            " OR content LIKE '%만원 이하의 벌금%' OR content LIKE '%만원 이하의 과태료%')",
            (law_name,)).fetchall()
        conn.close()
    except Exception:  # noqa: BLE001
        return []
    out = []
    for art_no, art_title, content in rows:
        text = re.sub(r"\s+", " ", content or "").strip()
        hits = sorted({m.group(0).strip() for m in re.finditer(
            r"\d+\s*년\s*이하의\s*징역|\d+\s*년\s*이하의\s*금고|무기\s*징역|"
            r"\d+\s*만\s*원\s*이하의\s*벌금|\d+\s*만\s*원\s*이하의\s*과태료|몰수|추징", text)})
        out.append({"art_no": art_no, "title": art_title, "text": text[:400], "hits": hits[:6]})
    return out[:20]


def digest(name: str) -> dict | None:
    name = name.strip()
    if not name or len(name) < 2:
        return None
    rec = {"law_name": name, "fetched_at": datetime.now(KST).isoformat(timespec="seconds")}
    try:
        page = fetch("https://www.law.go.kr/" + urllib.parse.quote("법령/" + name))
        rec.update(parse_law_page(page))
        if not rec.get("lsi_seq"):
            rec["status"] = rec.get("status") or "미확인"
        seq = rec.get("lsi_seq")
        if seq:
            doc = fetch(f"https://www.law.go.kr/LSW/lsRvsDocInfoR.do?lsiSeq={seq}")
            rec.update(parse_revision_doc(doc))
    except Exception as exc:  # noqa: BLE001
        rec["error"] = f"{type(exc).__name__}"
        rec["status"] = "미확인"
    rec["penalties"] = penalties_from_db(name)
    return rec


def target_names(limit: int) -> list[str]:
    conn = sqlite3.connect(f"file:{DATA / 'laws_ledger.db'}?mode=ro", uri=True, timeout=30)
    rows = conn.execute(
        "SELECT bill_name, prom_law_name, propose_dt FROM bills "
        "WHERE is_real_estate=1 OR is_special_law=1 OR COALESCE(prom_dt,propose_dt) >= date('now','-3 year') "
        "ORDER BY COALESCE(prom_dt,propose_dt) DESC").fetchall()
    conn.close()

    def base(n: str) -> str:
        n = re.sub(r"\s*\(대안\)\s*$", "", n or "")
        n = re.sub(r"\s*(일부개정법률안|전부개정법률안|제정법률안|개정법률안|법률안)$", "", n)
        return n.strip()

    scored: dict[str, int] = {}
    for bill_name, prom_law, propose in rows:
        if prom_law:
            scored[prom_law.strip()] = scored.get(prom_law.strip(), 0) + 5
        name = base(bill_name)
        if name and re.search(r"법$", name):
            scored[name] = scored.get(name, 0) + 1
    ordered = [n for n, _ in sorted(scored.items(), key=lambda kv: (-kv[1], kv[0]))]
    return ordered[:limit]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=1200)
    ap.add_argument("--workers", type=int, default=10)
    ap.add_argument("--names", default="")
    ap.add_argument("--budget", type=int, default=250)
    args = ap.parse_args()

    existing = {}
    if OUT.exists():
        existing = json.loads(OUT.read_text(encoding="utf-8"))
    names = [n.strip() for n in args.names.split(",") if n.strip()] or target_names(args.limit)
    todo = [n for n in names if n not in existing or existing[n].get("status") == "미확인"]
    print(f"대상 {len(names)}건 중 미수집 {len(todo)}건", flush=True)

    started = time.time()
    done = 0

    def work(name):
        try:
            return name, digest(name)
        except Exception as exc:  # noqa: BLE001
            return name, {"law_name": name, "status": "미확인", "error": str(exc)[:120]}

    with ThreadPoolExecutor(args.workers) as ex:
        futures = {ex.submit(work, n): n for n in todo}
        for fut in futures:
            pass
        for fut, name in futures.items():
            if time.time() - started > args.budget:
                break
            try:
                name, rec = fut.result()
            except Exception:  # noqa: BLE001
                continue
            if rec:
                with _lock:
                    existing[name] = rec
                    done += 1
                    if done % 50 == 0:
                        OUT.write_text(json.dumps(existing, ensure_ascii=False), encoding="utf-8")
                        print(f"[digest] {done}/{len(todo)}", flush=True)
    OUT.write_text(json.dumps(existing, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    ok = sum(1 for v in existing.values() if v.get("status") in ("현행", "폐지"))
    print(json.dumps({"stored": len(existing), "resolved": ok, "this_run": done}, ensure_ascii=False))


if __name__ == "__main__":
    main()
