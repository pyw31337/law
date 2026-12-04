#!/usr/bin/env python3
"""
scripts/collect_korean_law_live.py
렛츠로(Let's Law) 대한민국 실데이터 수집·동기화 엔진
1. 뉴스보드가 수집한 열린국회정보 22대 국회 의안 원장 동기화
   - 최신 발의 의안 + 주거·복지·육아·보험·노동 핵심 생활법안
2. 국가법령정보센터(law.go.kr) 정규 아카이브 동기화 (pyw31337/news:legal 단일 진실 소스)
   - 대법원/각급법원 판례(prec), 헌법재판소 결정례(detc), 법령해석례(expc) 2024~2026
3. statutes_master.db SQLite FTS5 갱신 및 원천별(외부수집 vs 큐레이션시드) 분리 기록
"""
from __future__ import annotations

import gzip
import hashlib
import html
import json
import re
import sqlite3
from datetime import datetime, timezone, timedelta
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit
from urllib.request import Request, urlopen

KST = timezone(timedelta(hours=9))
ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"

ASSEMBLY_SOURCE = "open.assembly.go.kr/nzmimeepazxkubdpn"
NEWS_POL_HEAD = "https://api.github.com/repos/pyw31337/news/commits/politicians"
NEWS_RAW = "https://raw.githubusercontent.com/pyw31337/news"
BILL_KEYWORDS = ("임대차", "아동수당", "영유아보육", "건강보험", "보험업법", "근로기준", "전세사기", "가족돌봄")

NEWS_LEGAL_RAW = "https://raw.githubusercontent.com/pyw31337/law/legal/legal/v1"  # 렛츠로 자체 아카이브(원본 소유). 예전: pyw31337/news:legal

DOMAIN_RULES = [
    ("주거·임대차", re.compile(r"임대차|전세|보증금|집합건물|공동주택|주택법|부동산|분양|재건축|전입신고")),
    ("복지·가족·육아", re.compile(r"아동|영유아|보육|가족|양육|출산|육아휴직|기초생활|복지|노인|장애인|교육|학교|돌봄|유류분|상속")),
    ("보험·의료", re.compile(r"보험|실손|건강보험|장기요양|의료|약관|배상책임|상해보험|생명보험|자동차보험")),
    ("노동·고용", re.compile(r"근로|임금|퇴직|고용보험|해고|산업안전|중대재해|산재|노동조합|주휴")),
    ("교통·도로", re.compile(r"교통사고|도로교통|자동차|음주운전|스쿨존|어린이보호구역|보행자")),
    ("금융·조세·기업", re.compile(r"자본시장|주주|상법|세법|소득세|법인세|지방세|상속세|증여세|취득세|부당이득")),
]


def clean_html_text(val: str) -> str:
    if not val:
        return ""
    s = html.unescape(str(val))
    s = re.sub(r"<br\s*/?>", " ", s, flags=re.IGNORECASE)
    s = re.sub(r"<[^>]+>", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def classify_domain(*parts: str) -> str:
    blob = " ".join(p for p in parts if p)
    for label, pat in DOMAIN_RULES:
        if pat.search(blob):
            return label
    return "민사·형사·행정"


def fetch_json(url: str, timeout: int = 20):
    req = Request(url, headers={"User-Agent": "LetsLaw/3.5 (+https://pyw31337.github.io/law/)"})
    with urlopen(req, timeout=timeout) as resp:
        raw = resp.read()
        if url.endswith(".gz"):
            raw = gzip.decompress(raw)
        return json.loads(raw.decode("utf-8"))


def select_assembly_bills(rows: list[dict], previous: list[dict]) -> list[dict]:
    by_number = {}
    bill_ids = set()
    for row in rows:
        number, identifier = row.get("no"), row.get("id")
        name = clean_html_text(row.get("name"))
        date = row.get("date")
        if (str(row.get("age")) != "22" or not re.fullmatch(r"22[0-9]+", str(number))
                or not isinstance(identifier, str) or not re.fullmatch(r"PRC_[A-Za-z0-9_]+", identifier)
                or not name
                or not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", str(date))):
            raise ValueError("invalid National Assembly record")
        if number in by_number or identifier in bill_ids:
            raise ValueError("duplicate National Assembly bill identity")
        bill_ids.add(identifier)
        committee = clean_html_text(row.get("committee"))
        detail = urlsplit(row.get("url") or "")
        host = detail.hostname or ""
        if (detail.scheme in {"http", "https"} and (host == "assembly.go.kr" or host.endswith(".assembly.go.kr"))
                and not detail.username and not detail.password):
            link = urlunsplit(("https", detail.netloc, detail.path, detail.query, ""))
        else:
            link = f"https://likms.assembly.go.kr/bill/billDetail.do?billId={identifier}"
        by_number[number] = {
            "id": f"bill:{number}", "source": "open.assembly.go.kr", "source_id": number,
            "bill_id": identifier, "bill_no": number, "bill_name": name, "age": "22",
            "proposer": clean_html_text(row.get("proposer")), "committee": committee or "소관위 배정 대기",
            "propose_dt": date, "proc_result": row.get("result") or "심사중",
            "proc_date": row.get("proc_date"), "domain": classify_domain(name, committee), "detail_link": link,
        }
    ordered = sorted(by_number.values(), key=bill_sort_key, reverse=True)
    selected = {}
    for old in previous:
        # Keep published IDs and refresh only matching official records.
        selected[old["id"]] = by_number.get(old.get("bill_no"), old)
    selected.update((bill["id"], bill) for bill in ordered[:100])
    for keyword in BILL_KEYWORDS:
        matches = [bill for bill in ordered if keyword in bill["bill_name"]]
        selected.update((bill["id"], bill) for bill in matches[:25])
    return sorted(selected.values(), key=bill_sort_key, reverse=True)


def bill_sort_key(bill: dict) -> tuple[str, str]:
    return bill.get("propose_dt") or "", bill.get("bill_no") or ""


def sync_assembly_bills(previous: dict, now: str) -> dict:
    old_meta = previous.get("meta") or {}
    try:
        sha = fetch_json(NEWS_POL_HEAD).get("sha", "")
        if not re.fullmatch(r"[a-f0-9]{40}", sha):
            raise ValueError("invalid NewsBoard revision")
        archive = f"{NEWS_RAW}/{sha}/bills_22.json"
        rows = fetch_json(archive)
        last_archive_count = old_meta.get("total_catalog_count", 0) if old_meta.get("archive_sha") else 0
        if not isinstance(rows, list) or len(rows) < max(100, last_archive_count * 0.99):
            raise ValueError("incomplete National Assembly ledger")
        bills = select_assembly_bills(rows, previous.get("bills") or [])
        catalog_hash = hashlib.sha256(json.dumps(
            sorted(rows, key=lambda row: row["no"]), ensure_ascii=False, sort_keys=True
        ).encode()).hexdigest()
        count = len(rows)
        previous_rows = {bill["id"]: bill for bill in previous.get("bills") or []}
        changed = sum(previous_rows.get(bill["id"]) != bill for bill in bills)
        attempt = {"observed_at": now, "status": "mirrored" if changed else "unchanged",
                   "received": count, "changed": changed}
        return {
            "schema": "letslaw.bills.v1",
            "updated_at": now if changed else previous.get("updated_at", now),
            "source": ASSEMBLY_SOURCE,
            "meta": {"total_catalog_count": count, "archive": archive, "archive_sha": sha,
                     "catalog_sha256": catalog_hash,
                     "latest_propose_dt": max(row["date"] for row in rows)},
            "count": len(bills), "bills": bills, "last_attempt": attempt,
        }
    except (OSError, ValueError, AttributeError, TypeError) as exc:
        print(f"[warn] NewsBoard National Assembly ledger: {type(exc).__name__}: {exc}")
        if not previous.get("bills"):
            raise
        return {**previous, "last_attempt": {"observed_at": now, "status": "failed", "received": 0, "changed": 0}}


def collect_lawgo_sync() -> tuple[dict, list[dict], list[dict], list[dict]]:
    """pyw31337/news:legal 브랜치의 공식 LAW_OC 실수집 아카이브 동기화."""
    coverage = fetch_json(f"{NEWS_LEGAL_RAW}/coverage.json", timeout=20)
    index_meta = fetch_json(f"{NEWS_LEGAL_RAW}/index.json", timeout=20)

    prec_rows: list[dict] = []
    for yr in (2026, 2025):
        try:
            arr = fetch_json(f"{NEWS_LEGAL_RAW}/lawgo/prec/{yr}.json.gz", timeout=25)
            for item in arr:
                m = item.get("meta") or {}
                s = item.get("summary") or {}
                seq = str(m.get("판례일련번호") or (item.get("id", "").split(":")[-1]))
                if not seq:
                    continue
                case_name = clean_html_text(m.get("사건명", ""))
                holding = clean_html_text(s.get("판결요지") or s.get("판시사항") or "")
                statutes = clean_html_text(s.get("참조조문") or "")
                prec_rows.append({
                    "id": f"prec:{seq}",
                    "source": "law.go.kr/prec",
                    "source_id": seq,
                    "urn": f"urn:law:prec:{seq}",
                    "case_name": case_name or m.get("사건번호", ""),
                    "case_number": m.get("사건번호", ""),
                    "court": m.get("법원명") or "법원",
                    "case_type": m.get("사건종류명") or "",
                    "judgment_date": m.get("선고일자", ""),
                    "presiding_judge": ", ".join((item.get("justices") or [])[:3]) or "재판부",
                    "holding": holding or f"{case_name} ({m.get('사건번호', '')})",
                    "key_statutes": [x.strip() for x in re.split(r"[,·]", statutes) if x.strip()][:5],
                    "category": classify_domain(case_name, holding, statutes),
                    "official_url": f"https://www.law.go.kr/LSW/precInfoP.do?precSeq={seq}",
                    "provenance": "external_lawgo_sync",
                })
        except Exception as e:
            print(f"[warn] prec {yr} fetch error: {e}")

    detc_rows: list[dict] = []
    try:
        arr = fetch_json(f"{NEWS_LEGAL_RAW}/lawgo/detc/2026.json.gz", timeout=25)
        for item in arr[:300]:
            m = item.get("meta") or {}
            seq = str(m.get("헌재결정례일련번호") or (item.get("id", "").split(":")[-1]))
            if not seq:
                continue
            cname = clean_html_text(m.get("사건명", ""))
            detc_rows.append({
                "id": f"detc:{seq}",
                "source": "law.go.kr/detc",
                "source_id": seq,
                "urn": f"urn:law:detc:{seq}",
                "case_name": cname or m.get("사건번호", ""),
                "case_number": m.get("사건번호", ""),
                "court": "헌법재판소",
                "judgment_date": m.get("종국일자", ""),
                "category": classify_domain(cname),
                "official_url": f"https://www.law.go.kr/LSW/detcInfoP.do?detcSeq={seq}",
                "provenance": "external_lawgo_sync",
            })
    except Exception as e:
        print(f"[warn] detc 2026 fetch error: {e}")

    expc_rows: list[dict] = []
    for yr in (2026, 2025):
        try:
            arr = fetch_json(f"{NEWS_LEGAL_RAW}/lawgo/expc/{yr}.json.gz", timeout=25)
            for item in arr:
                m = item.get("meta") or {}
                s = item.get("summary") or {}
                seq = str(m.get("법령해석례일련번호") or (item.get("id", "").split(":")[-1]))
                if not seq:
                    continue
                title = clean_html_text(m.get("안건명", ""))
                summary = clean_html_text(s.get("회답") or s.get("질의요지") or "")
                expc_rows.append({
                    "id": f"expc:{seq}",
                    "source": "law.go.kr/expc",
                    "source_id": seq,
                    "title": title,
                    "case_no": m.get("안건번호", ""),
                    "requester": m.get("질의기관명", ""),
                    "responder": m.get("회신기관명", "법제처"),
                    "reply_date": m.get("회신일자", ""),
                    "summary": summary[:400],
                    "domain": classify_domain(title, summary),
                    "official_url": f"https://www.law.go.kr/LSW/expcInfoP.do?expcSeq={seq}",
                    "provenance": "external_lawgo_sync",
                })
        except Exception as e:
            print(f"[warn] expc {yr} fetch error: {e}")

    summary_meta = {
        "coverage": coverage,
        "index": index_meta,
    }
    return summary_meta, prec_rows, detc_rows, expc_rows


def update_sqlite_fts(bills: list[dict], prec_rows: list[dict], expc_rows: list[dict]):
    db_path = DATA / "statutes_master.db"
    if not db_path.exists():
        return
    with sqlite3.connect(db_path) as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS korean_bills_live (
                id TEXT PRIMARY KEY,
                bill_no TEXT,
                bill_name TEXT,
                committee TEXT,
                proposer TEXT,
                propose_dt TEXT,
                proc_result TEXT,
                domain TEXT,
                detail_link TEXT
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS lawgo_expc_live (
                id TEXT PRIMARY KEY,
                case_no TEXT,
                title TEXT,
                requester TEXT,
                responder TEXT,
                reply_date TEXT,
                domain TEXT,
                summary TEXT,
                official_url TEXT
            )
        """)
        for b in bills:
            conn.execute(
                "INSERT OR REPLACE INTO korean_bills_live VALUES (?,?,?,?,?,?,?,?,?)",
                (b["id"], b["bill_no"], b["bill_name"], b["committee"], b["proposer"],
                 b["propose_dt"], b["proc_result"], b["domain"], b["detail_link"]),
            )
        for e in expc_rows:
            conn.execute(
                "INSERT OR REPLACE INTO lawgo_expc_live VALUES (?,?,?,?,?,?,?,?,?)",
                (e["id"], e["case_no"], e["title"], e["requester"], e["responder"],
                 e["reply_date"], e["domain"], e["summary"], e["official_url"]),
            )
        # Also upsert real synced precedents into existing precedents table if schema matches
        cols = {r[1] for r in conn.execute("PRAGMA table_info(precedents)").fetchall()}
        if {"id", "case_number", "title", "court", "decision_date", "holding"}.issubset(cols):
            for p in prec_rows[:500]:
                conn.execute(
                    "INSERT OR REPLACE INTO precedents (id, case_number, title, court, decision_date, holding, practical_guide) VALUES (?,?,?,?,?,?,?)",
                    (p["id"], p["case_number"], p["case_name"], p["court"], p["judgment_date"],
                     p["holding"], p["official_url"]),
                )
        conn.commit()


def collect_lawgo_archive(db_path: Path) -> dict:
    """news:legal 아카이브 전 연도(판례 2017~, 헌재 1998~, 해석례 2005~)를 statutes_master.db 의 lawgo_decisions 로 옮긴다.
    예전에는 최근 1~2년만 가져와 판례가 66건으로 보였다. 실제 건수는 이 함수가 DB 에 넣은 행 수다(고정 숫자 없음)."""
    counts = {"prec": 0, "detc": 0, "expc": 0}
    errors = []
    if not db_path.exists():
        return {"counts": counts, "errors": ["statutes_master.db 없음"]}
    spec = {
        "prec": (range(2026, 2009, -1), "판례일련번호", "사건번호", "사건명", "법원명", "선고일자", "판결요지", "precInfoP.do?precSeq="),
        "detc": (range(2026, 1997, -1), "헌재결정례일련번호", "사건번호", "사건명", None, "종국일자", None, "detcInfoP.do?detcSeq="),
        "expc": (range(2026, 2004, -1), "법령해석례일련번호", "안건번호", "안건명", "회신기관명", "회신일자", "회답", "expcInfoP.do?expcSeq="),
    }
    with sqlite3.connect(db_path) as conn:
        conn.execute("""CREATE TABLE IF NOT EXISTS lawgo_decisions (
            id TEXT PRIMARY KEY, kind TEXT, case_no TEXT, title TEXT, court TEXT,
            decided TEXT, summary TEXT, official_url TEXT)""")
        conn.execute("CREATE INDEX IF NOT EXISTS lawgo_decisions_kind_date ON lawgo_decisions(kind, decided)")
        for kind, (years, k_id, k_no, k_title, k_court, k_date, k_sum, path) in spec.items():
            for yr in years:
                try:
                    arr = fetch_json(f"{NEWS_LEGAL_RAW}/lawgo/{kind}/{yr}.json.gz", timeout=60)
                except Exception as e:
                    if "404" not in str(e):
                        errors.append(f"{kind} {yr}: {str(e)[:80]}")
                    continue
                rows = []
                for item in arr:
                    m = item.get("meta") or {}
                    sm = item.get("summary") or {}
                    seq = str(m.get(k_id) or str(item.get("id", "")).split(":")[-1])
                    if not seq:
                        continue
                    court = "헌법재판소" if kind == "detc" else (m.get(k_court) or ("법제처" if kind == "expc" else "법원"))
                    summ = clean_html_text(sm.get(k_sum) or sm.get("판시사항") or sm.get("질의요지") or "")[:600] if k_sum else ""
                    rows.append((f"{kind}:{seq}", kind, m.get(k_no, ""), clean_html_text(m.get(k_title, "")), court,
                                 m.get(k_date, ""), summ, f"https://www.law.go.kr/LSW/{path}{seq}"))
                conn.executemany("INSERT OR REPLACE INTO lawgo_decisions VALUES (?,?,?,?,?,?,?,?)", rows)
                conn.commit()
        for kind in counts:
            counts[kind] = conn.execute("SELECT count(*) FROM lawgo_decisions WHERE kind=?", (kind,)).fetchone()[0]
    return {"counts": counts, "errors": errors[:10]}


def main():
    DATA.mkdir(parents=True, exist_ok=True)
    now_kst = datetime.now(KST).isoformat()

    lawgo_meta, prec_rows, detc_rows, expc_rows = collect_lawgo_sync()

    # Load existing curated precedents so we preserve them cleanly with explicit provenance
    prec_path = DATA / "precedents_db.json"
    existing_curated = []
    if prec_path.exists():
        old = json.loads(prec_path.read_text(encoding="utf-8"))
        for row in old.get("precedents") or []:
            if not str(row.get("id", "")).startswith("prec:"):
                r = dict(row)
                r.setdefault("provenance", "curated_seed")
                r.setdefault("judgment_date", "선고 확정")
                r.setdefault("holding", r.get("summary", ""))
                r.setdefault("urn", f"urn:law:curated:{r.get('id')}")
                existing_curated.append(r)

    # Sort prec_rows descending by judgment_date, then combine curated + top recent external for web UI
    prec_rows.sort(key=lambda x: x.get("judgment_date", ""), reverse=True)
    detc_rows.sort(key=lambda x: x.get("judgment_date", ""), reverse=True)
    expc_rows.sort(key=lambda x: x.get("reply_date", ""), reverse=True)

    bills_path = DATA / "korean_bills_live.json"
    previous = json.loads(bills_path.read_text(encoding="utf-8")) if bills_path.exists() else {}
    bills_payload = sync_assembly_bills(previous, now_kst)
    bills = bills_payload["bills"]
    attempt = bills_payload["last_attempt"]
    bills_path.write_text(json.dumps(bills_payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    # Save live synced Law.go.kr Korean legal intelligence
    lawgo_cats = lawgo_meta["coverage"].get("categories", {})
    total_archive_count = sum(
        int(lawgo_cats[k].get("current") or 0)
        for k in ("court_precedent", "constitutional", "interpretation", "administrative_appeal")
        if k in lawgo_cats
    )
    lawgo_payload = {
        "schema": "letslaw.lawgo_sync.v1",
        "updated_at": now_kst,
        "source": "law.go.kr (synced via pyw31337/news:legal)",
        "archive_updated_at": lawgo_meta["index"].get("updated"),
        "archive_totals": {
            "court_precedent": lawgo_cats.get("court_precedent", {}).get("current", 0),
            "constitutional": lawgo_cats.get("constitutional", {}).get("current", 0),
            "interpretation": lawgo_cats.get("interpretation", {}).get("current", 0),
            "administrative_appeal": lawgo_cats.get("administrative_appeal", {}).get("current", 0),
            "total": total_archive_count,
        },
        "recent_synced_counts": {
            "prec": len(prec_rows),
            "detc": len(detc_rows),
            "expc": len(expc_rows),
        },
        "precedents_recent": prec_rows[:120],
        "constitutional_recent": detc_rows[:60],
        "interpretations_recent": expc_rows[:80],
    }
    (DATA / "korean_lawgo_live.json").write_text(
        json.dumps(lawgo_payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )

    # Update precedents_db.json with BOTH 'cases' (for index.html!) and 'precedents'
    combined_cases = existing_curated + prec_rows[:60]
    prec_db_payload = {
        "status": "GENUINE_LIVE_AND_CURATED",
        "crawling_mode": "KOREAN_LAWGO_PLUS_ASSEMBLY_MIRROR",
        "updated_at": now_kst,
        "counts": {
            "curated_seed": len(existing_curated),
            "external_precedents_synced": len(prec_rows),
            "external_constitutional_synced": len(detc_rows),
            "external_interpretations_synced": len(expc_rows),
            "assembly_bills_retained": len(bills),
            "lawgo_archive_total": total_archive_count,
        },
        "total_cases": len(combined_cases),
        "cases": combined_cases,
        "precedents": existing_curated,
    }
    prec_path.write_text(
        json.dumps(prec_db_payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )

    # Update SQLite FTS DB
    update_sqlite_fts(bills, prec_rows, expc_rows)
    archive = collect_lawgo_archive(DATA / "statutes_master.db")
    (DATA / "lawgo_archive_sync.json").write_text(json.dumps({"schema": "letslaw.archive_sync.v1", "updated_at": now_kst, "decisions_in_db": archive["counts"], "errors": archive["errors"]}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("[archive]", archive)

    print(
        f"[OK] Assembly ledger={attempt['received']}, changed={attempt['changed']}, "
        f"retained={len(bills)}, status={attempt['status']}, "
        f"lawgo prec={len(prec_rows)}, detc={len(detc_rows)}, expc={len(expc_rows)}, "
        f"archive_total={total_archive_count:,}"
    )


if __name__ == "__main__":
    main()
