#!/usr/bin/env python3
"""scripts/build_case_analysis.py — 판례 심층 분석 산출물 (RULE #78).

`data/prec_analysis.db`(판례별 구조화 레코드)와 `data/lawgo_prec.db`(전체 색인),
`data/archive/statutes.json`(현행 조문 목록)를 읽어 화면이 바로 쓰는 정적 JSON을 만든다.

산출물 (`data/analysis/`)
- meta.json          : 수집·분석 커버리지 실측치(화면 상단 수치의 근거)
- facets.json        : 형량구간·범죄·장소·대상·지역·연대별 건수
- index/<crime>.json : 목록용 압축 행(범죄 대분류별로 나눠 모바일에서 필요한 것만 읽는다)
- detail/<crime>.json: 사건 상세(주문 발췌·참조조문·인물·심급 언급) — 목록에서 사건을 열 때만
- chains.json        : 1심→2심→3심 형량 변화 체인
- trends.json        : 연대별·범죄별 선고형 통계(중앙값·평균·구간 분포)
- featured.json      : 형량이 크게 바뀐 사건·중형 사건 하이라이트
"""
from __future__ import annotations

import json
import os
import re
import sqlite3
import statistics
import sys
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path

KST = timezone(timedelta(hours=9))
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))
import case_headline  # noqa: E402
from case_extract import civil_instance, is_criminal  # noqa: E402
import law_names  # noqa: E402
DATA = ROOT / "data"
OUT = DATA / "analysis"
SOURCE_DB = DATA / "lawgo_prec.db"
STATUTES = DATA / "archive" / "statutes.json"      # 화면에 조문이 있는 법령 전체

CIVIL = "민사·행정"      # 형사가 아닌 사건. 범죄 분류·형량 통계에 넣지 않는다
CRIME_ORDER = ["살인", "성폭력", "상해·폭행", "절도·강도", "사기·횡령·배임", "마약",
               "교통사고", "뇌물·공직", "조세·경제", "사이버·명예", "공안·국가", "기타"]
GRADES = ["20년 이상", "15년 이상", "10년 이상", "5년 이상", "3년 이상", "3년 미만"]


def slug(name: str) -> str:
    table = {"살인": "murder", "성폭력": "sex", "상해·폭행": "assault", "절도·강도": "theft",
             "사기·횡령·배임": "fraud", "마약": "drug", "교통사고": "traffic", "뇌물·공직": "corrupt",
             "조세·경제": "econ", "사이버·명예": "cyber", "공안·국가": "security",
             "과실치사상": "negligence", "기타": "etc"}
    return table.get(name, "etc")


def decade(year: int) -> str:
    if not year:
        return ""
    return f"{(year // 10) * 10}년대"


def median(values: list[float]) -> float | None:
    return round(statistics.median(values), 2) if values else None


def load_laws() -> tuple[dict[str, str], dict[str, str], dict[str, set]]:
    """({정규화한 이름: 법령ID}, {법령ID: 현행 시행일 YYYYMMDD}, {법령ID: 현행 조문 표기})"""
    rows = json.loads(STATUTES.read_text(encoding="utf-8")) if STATUTES.exists() else []
    present = {}
    for r in rows:
        path = STATUTES.parent / "law" / f"{r[0]}.json"
        if path.exists():
            present[r[0]] = {a[0] for a in json.loads(path.read_text(encoding="utf-8"))["articles"]}
    names, enforced = {law_names.key(r[1]): r[0] for r in rows}, {r[0]: r[3] for r in rows}
    # 배포 때 합치는 나머지 현행 법령(legal 브랜치)도 잇는다. 원장이 없으면 화면용 법령만으로 만든다
    root = os.environ.get("LETSLAW_LEGAL_ROOT", "")
    for path in sorted((Path(root) / "statutes").glob("[0-9]*.json")) if root else []:
        d = json.loads(path.read_text(encoding="utf-8"))
        if d["id"] not in enforced and d.get("articles"):
            names.setdefault(law_names.key(d["name"]), d["id"])
            enforced[d["id"]] = d["enforced"]
            present[d["id"]] = {a[0] for a in d["articles"]}
    return names, enforced, present


def link_statutes(cited: list[dict], decided: str, laws: dict, enforced: dict,
                  present: dict) -> list[dict]:
    """판결문이 인용한 조문을 현행 법령에 잇는다. past=1 은 지금 조문이 판결 뒤에 시행된 것이라
    판결 당시와 내용이 다를 수 있다는 뜻이다(화면에 표시한다).
    gone=1 은 법령은 찾았지만 현행에 그 조문이 없다는 뜻이다(삭제·이동 또는 판독 오류). 링크를 걸지 않는다."""
    day = re.sub(r"\D", "", decided or "")[:8]
    out = []
    for st in cited:
        law_id, old = law_names.resolve(st["law"], laws)
        row = {"law": st["law"], "article": st["article"], "sub": st["sub"], "law_id": law_id}
        label = f"제{st['article']}조" + (f"의{st['sub']}" if st["sub"] else "")
        if law_id and label not in present.get(law_id, ()):
            row.update(law_id="", gone=1)
        elif law_id and (old or not day or day < enforced.get(law_id, "")):
            row["past"] = 1
        out.append(row)
    return out


def cite_table(linked: list[list[dict]]) -> dict:
    """조문별 인용 판례 수. 한 판례가 같은 조문을 여러 번 적어도 한 건으로 센다."""
    laws: dict[str, dict] = {}
    total = hit = gone = 0
    for statutes in linked:
        total += len(statutes)
        by_law: dict[str, set] = defaultdict(set)
        for s in statutes:
            gone += s.get("gone", 0)
            if s["law_id"]:
                hit += 1
                by_law[s["law_id"]].add(f"{s['article']}-{s['sub']}" if s["sub"] else str(s["article"]))
        for law_id, arts in by_law.items():
            row = laws.setdefault(law_id, {"n": 0, "a": Counter()})
            row["n"] += 1
            row["a"].update(arts)
    return {"schema": "letslaw.analysis.law_cites.v1", "cases": len(linked), "citations": total,
            "linked": hit + gone, "linked_article": hit,
            "laws": {k: {"n": v["n"], "a": dict(v["a"])} for k, v in sorted(laws.items())}}


def neutralize(rec: dict) -> dict:
    """형사가 아닌 사건에서 본문 단어로 잘못 뽑힌 죄명·형량을 지운다(관세법을 다룬 손해배상 ≠ 관세 포탈)."""
    rec["crime"] = {"primary": CIVIL, "cats": [], "traffic": []}
    rec["sentence"] = {**(rec.get("sentence") or {}), "years": 0, "life": False, "suspended": False, "fine": 0,
                       "source": "주문"}
    rec["instance"] = civil_instance(rec.get("case_no") or "") or rec.get("instance") or 0
    rec.update(grade="", instance_sentences=[], places=[], targets=[])
    rec["persons"] = {**(rec.get("persons") or {}), "prosecutors": []}
    return rec


def load_records() -> list[dict]:
    import case_store
    out = []
    for seq, rec in case_store.load_all().items():
        rec["seq"] = seq
        rec["id"] = rec.get("id") or f"prec:{seq}"
        if rec.get("case_no") and not is_criminal(rec["case_no"]):
            neutralize(rec)
        rec["year"] = int(rec.get("case_year") or (rec.get("decided") or "")[:4] or 0) or 0
        out.append(rec)
    # 같은 (법원, 사건번호, 심급)은 한 건만 — 판례가 중복 등재된 경우가 있다
    seen, deduped = {}, []
    for rec in out:
        key = (rec.get("court") or "", rec.get("case_no") or "", rec.get("instance") or 0)
        cur = seen.get(key)
        if cur is None or (rec.get("text_len") or 0) > (cur.get("text_len") or 0):
            seen[key] = rec
    deduped = list(seen.values())
    deduped.sort(key=lambda r: (r.get("decided") or ""), reverse=True)
    return deduped


# ------------------------------------------------------------------ 심급 체인
class UF:
    def __init__(self) -> None:
        self.parent: dict[str, str] = {}

    def find(self, x: str) -> str:
        self.parent.setdefault(x, x)
        while self.parent[x] != x:
            self.parent[x] = self.parent[self.parent[x]]
            x = self.parent[x]
        return x

    def union(self, a: str, b: str) -> None:
        ra, rb = self.find(a), self.find(b)
        if ra != rb:
            self.parent[rb] = ra


def norm_court(c: str) -> str:
    c = re.sub(r"^[\d.,\s]+", "", c or "")
    c = re.sub(r"\s+", "", c)
    c = c.replace("지법", "지방법원").replace("고법", "고등법원")
    c = c.replace("법원지원", "지원")
    return c


def build_chains(records: list[dict]) -> tuple[list[dict], dict[str, str]]:
    """같은 사건번호가 다른 법원에 있을 수 있으므로 (법원, 사건번호)로 잇는다."""
    by_no: dict[str, list[dict]] = defaultdict(list)
    for rec in records:
        if rec.get("case_no"):
            by_no[rec["case_no"]].append(rec)
    by_key = {(norm_court(r.get("court")), r["case_no"]): r for r in records if r.get("case_no")}

    def parent_of(rec: dict) -> dict | None:
        ap = rec.get("appeal") or {}
        pno = ap.get("case_no")
        if not pno or pno == rec.get("case_no"):
            return None
        court = ap.get("court")
        if court:
            hit = by_key.get((norm_court(court), pno))
            if hit:
                return hit
        pool = [r for r in by_no.get(pno, []) if (r.get("instance") or 9) < (rec.get("instance") or 0)]
        return pool[0] if len(pool) == 1 else None

    uf = UF()
    for rec in records:
        if not rec.get("case_no"):
            continue
        uf.find(rec["id"])
    for rec in records:
        if not rec.get("case_no"):
            continue
        parent = parent_of(rec)
        if parent:
            uf.union(parent["id"], rec["id"])
    groups: dict[str, list[dict]] = defaultdict(list)
    for rec in records:
        if rec.get("case_no"):
            groups[uf.find(rec["id"])].append(rec)
    chains = []
    for root, members in groups.items():
        if len(members) < 2:
            continue
        # 심급마다 한 건만 — 형량이 있는 건 → 판결문이 긴 건
        picked: dict[int, dict] = {}
        for m in members:
            inst = m.get("instance") or 0
            score = (1 if (m.get("sentence") or {}).get("years") else 0, m.get("text_len") or 0)
            cur = picked.get(inst)
            if not cur or score > (1 if (cur.get("sentence") or {}).get("years") else 0, cur.get("text_len") or 0):
                picked[inst] = m
        if len(picked) < 2:
            continue
        members = [picked[k] for k in sorted(picked)]
        nodes = []
        for m in members:
            s = m.get("sentence") or {}
            nodes.append({
                "id": m["id"], "seq": m["seq"], "case_no": m["case_no"], "court": m.get("court"),
                "date": m.get("decided"), "instance": m.get("instance"),
                "years": (0 if (s.get("source") == "본문언급" and m.get("instance") == 3) else (s.get("years") or 0)),
                "suspended": bool(s.get("suspended")), "src": s.get("source") or "주문",
                "fine": s.get("fine") or 0, "life": bool(s.get("life")),
                "disposition": s.get("disposition") or [], "order": (m.get("order_excerpt") or "")[:160],
            })
        # 형량이 확인된 노드만으로 변화를 잰다. 무기(99)가 끼면 숫자 차이는 의미가 없다.
        sent_nodes = [n for n in nodes if n["years"] and n["src"] == "주문"]
        first = sent_nodes[0] if sent_nodes else None
        last = sent_nodes[-1] if len(sent_nodes) > 1 else None
        delta = None
        if first and last and first["years"] < 99 and last["years"] < 99:
            delta = round(last["years"] - first["years"], 2)
        chain = {
            "id": "chain:" + members[0]["id"], "case_no": members[0]["case_no"],
            "crime": (members[0].get("crime") or {}).get("primary") or "기타",
            "title": members[0].get("title"), "region": members[0].get("region"),
            "start_year": min((n["date"] or "")[:4] for n in nodes if n["date"]) if any(n["date"] for n in nodes) else "",
            "nodes": nodes, "delta": delta,
            "life_change": bool(any(n["years"] >= 99 for n in nodes[:2])),
            "outcome": (nodes[-1]["disposition"][0] if nodes[-1]["disposition"] else ""),
        }
        chains.append(chain)
    chains.sort(key=lambda c: (-abs(c["delta"] or 0), -(c["nodes"][-1]["years"] or 0)))
    chain_of = {}
    for c in chains:
        for n in c["nodes"]:
            chain_of[n["id"]] = c["id"]
    return chains, chain_of


# ------------------------------------------------------------------ 통계
def appeal_stats(chains: list[dict]) -> dict:
    """1심 주문이 실형(집행유예·무기 제외)인 사건이 2심에서 어떻게 됐는지 센다.

    - 2심 주문이 항소를 기각하고 원심을 깨지 않았으면 형량은 그대로다. 이때 본문에 언급된
      다른 숫자는 쓰지 않는다(항소기각을 빼면 '줄었다'가 부풀려진다).
    - 원심을 깬 사건은 2심 주문에서 실형이 확인된 것만 비교한다(무죄·벌금·집행유예는 뺀다).
    """
    out = {"down": 0, "same": 0, "up": 0}
    for c in chains:
        n = {x["instance"]: x for x in c["nodes"]}
        first, second = n.get(1), n.get(2)
        if not first or not second:
            continue
        if not _prison(first):
            continue
        order = second["order"]
        if "기각" in order and "파기" not in order:
            out["same"] += 1
        elif _prison(second):
            a, b = first["years"], second["years"]
            out["down" if b < a else "up" if b > a else "same"] += 1
    out["total"] = sum(out.values())
    return out


def _prison(node: dict) -> bool:
    return bool(node["years"]) and node["years"] < 99 and node["src"] == "주문" and not node["suspended"] and not node["life"]


def rep_sentences(records: list[dict], chains: list[dict]) -> list[dict]:
    """사건 1건당 한 번만 세도록 대표 심급(1심 우선, 없으면 가장 낮은 심급)의 형량을 고른다."""
    by_id = {r["id"]: r for r in records}
    seen: set[str] = set()
    out = []
    for chain in chains:
        pool = [by_id[n["id"]] for n in chain["nodes"] if n["id"] in by_id]
        seen.update(n["id"] for n in chain["nodes"])
        with_sentence = [r for r in pool if (r.get("sentence") or {}).get("years")
                         and ((r.get("sentence") or {}).get("source") or "주문") == "주문"]
        if with_sentence:
            with_sentence.sort(key=lambda r: (r.get("instance") or 9))
            out.append(with_sentence[0])
    for rec in records:
        if rec["id"] in seen:
            continue
        if not rec.get("year"):
            continue
        if (rec.get("sentence") or {}).get("years") and ((rec.get("sentence") or {}).get("source") or "주문") == "주문":
            out.append(rec)
    return out


def trend_table(rows: list[dict]) -> dict:
    table: dict[str, dict[str, dict]] = {}
    for rec in rows:
        crime = (rec.get("crime") or {}).get("primary") or "기타"
        dec = decade(rec.get("year") or 0)
        s = rec.get("sentence") or {}
        if not dec or not s.get("years"):
            continue
        cell = table.setdefault(crime, {}).setdefault(dec, {"n": 0, "years": [], "suspended": 0, "life": 0, "over10": 0})
        cell["n"] += 1
        # 무기징역의 내부 표기 99년은 기간이 아니다. 평균·중앙값·최댓값에 섞지 않고 건수(life)로만 센다.
        is_life = bool(s.get("life")) or float(s["years"]) >= 99
        if not is_life and not s.get("suspended"):
            cell["years"].append(float(s["years"]))
        cell["suspended"] += 1 if s.get("suspended") else 0
        cell["life"] += 1 if is_life else 0
        cell["over10"] += 1 if is_life or float(s["years"]) >= 10 else 0
    out = {}
    for crime, decades in table.items():
        if sum(v["n"] for v in decades.values()) < 3:
            continue
        out[crime] = {}
        for dec, v in sorted(decades.items()):
            out[crime][dec] = {
                "n": v["n"], "finite_n": len(v["years"]),
                "median": median(v["years"]),
                "mean": round(sum(v["years"]) / len(v["years"]), 2) if v["years"] else None,
                "max": max(v["years"]) if v["years"] else None,
                "suspended_rate": round(100 * v["suspended"] / v["n"], 1) if v["n"] else 0,
                "over10_rate": round(100 * v["over10"] / v["n"], 1) if v["n"] else 0,
                "life": v["life"],
            }
    return out


def facts_source(records: list[dict], chains: list[dict]) -> dict[str, dict]:
    """레코드 id → 사실(범죄사실)을 담은 레코드. 같은 체인 안에서 가장 낮은 심급을 쓴다."""
    by_id = {r["id"]: r for r in records}
    out: dict[str, dict] = {}
    for chain in chains:
        pool = [by_id[n["id"]] for n in chain["nodes"] if n["id"] in by_id]
        pool.sort(key=lambda r: (r.get("instance") or 9))
        # 같은 사건으로 이어 붙였어도 죄명이 다르면 다른 사건의 사실을 가져오지 않는다
        def same_crime(a: dict, b: dict) -> bool:
            ca = (a.get("crime") or {}).get("primary") or ""
            cb = (b.get("crime") or {}).get("primary") or ""
            return not ca or not cb or ca == cb
        src = next((r for r in pool if (r.get("hl") or {}).get("core") and same_crime(r, pool[0])), None)
        if src is None:
            src = next((r for r in pool if (r.get("hl") or {}).get("facts")), pool[0] if pool else None)
        for r in pool:
            if src is not None:
                out[r["id"]] = src
    for r in records:
        out.setdefault(r["id"], r)
    return out


def chain_nodes_for(chain: dict | None) -> list[dict]:
    """헤드라인 꼬리에 쓸 심급별 형량([{instance, label}])."""
    if not chain:
        return []
    return [{"instance": n.get("instance") or 0, "label": case_headline.node_label(n)} for n in chain["nodes"]]


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    for sub in ("index", "detail", "chains"):
        (OUT / sub).mkdir(exist_ok=True)
    news = {}
    news_path = OUT / "news.json"
    if news_path.exists():
        try:
            news = json.loads(news_path.read_text(encoding="utf-8")).get("items", {})
        except json.JSONDecodeError:
            news = {}
    records = load_records()
    chains, chain_of = build_chains(records)
    chain_by_id = {c["id"]: c for c in chains}
    # 사건 헤드라인·요약의 사실 근거 — 같은 사건(심급 체인)에서 가장 낮은 심급의 판결문이
    # 범죄사실을 담고 있다. 상고심 판결문에는 사실이 거의 없기 때문에 이어 붙인다.
    facts_src = facts_source(records, chains)

    # 법조문 이름 정규화(자체 조문 DB 와 맞추기)
    laws, enforced, present = load_laws()
    linked: list[list[dict]] = []

    index_buckets: dict[str, list] = defaultdict(list)
    detail_buckets: dict[str, dict] = defaultdict(dict)
    all_rows: list[list] = []
    head_by_year: dict[str, dict[str, list]] = defaultdict(dict)
    facet = {"crime": Counter(), "grade": Counter(), "place": Counter(), "target": Counter(),
             "region": Counter(), "decade": Counter(), "traffic": Counter(), "instance": Counter(),
             "suspended": Counter()}
    with_sentence = 0
    for rec in records:
        s = rec.get("sentence") or {}
        crime = (rec.get("crime") or {}).get("primary") or "기타"
        y = s.get("years") or 0
        if y:
            with_sentence += 1
        grade = rec.get("grade") or ""
        criminal = crime != CIVIL
        if criminal:
            facet["crime"][crime] += 1
        facet["region"][rec.get("region") or "미상"] += 1
        facet["decade"][decade(rec.get("year") or 0) or "연도 미상"] += 1
        facet["instance"][f"{rec.get('instance') or 0}심" if rec.get("instance") else "미상"] += 1
        if grade:
            facet["grade"][grade] += 1
        if s.get("suspended"):
            facet["suspended"]["집행유예"] += 1
        for p in rec.get("places") or []:
            facet["place"][p["name"] if isinstance(p, dict) else str(p)] += 1
        for t in rec.get("targets") or []:
            facet["target"][t["name"] if isinstance(t, dict) else str(t)] += 1
        for t in (rec.get("crime") or {}).get("traffic") or []:
            facet["traffic"][t] += 1

        statutes = link_statutes(rec.get("statutes") or [], rec.get("decided") or "", laws, enforced, present)
        linked.append(statutes)
        chain = chain_by_id.get(chain_of.get(rec["id"], ""))
        story = case_headline.compose(rec, facts_src.get(rec["id"]), news.get(rec["seq"]),
                                      chain_nodes_for(chain))
        row = [
            rec["seq"], rec["case_no"], (rec.get("title") or "")[:70], (rec.get("court") or "")[:20],
            (rec.get("decided") or "")[:10], rec.get("instance") or 0, crime,
            ",".join((rec.get("crime") or {}).get("cats") or []), grade, y,
            1 if s.get("suspended") else 0, rec.get("region") or "",
            ",".join(p["name"] if isinstance(p, dict) else str(p) for p in rec.get("places") or []),
            ",".join(t["name"] if isinstance(t, dict) else str(t) for t in rec.get("targets") or []),
            len(statutes), sum(len(v) for v in (rec.get("persons") or {}).values()),
            1 if chain else 0, (chain["id"] if chain else ""),
            story["headline"], story["summary"][:120], 1 if story["source"] == "news" else 0,
        ]
        if criminal:                    # 형량·범죄별 목록은 형사 사건만
            index_buckets[slug(crime)].append(row)
            all_rows.append(row)
        if story["headline"]:
            head_by_year[(rec.get("decided") or "")[:4] or "0000"][str(rec["seq"])] = [
                story["headline"], 1 if story["source"] == "news" else 0]
        block = str(int(rec["seq"]) // 1000) if str(rec["seq"]).isdigit() else "x"
        detail_buckets[block][rec["seq"]] = {
            "id": rec["id"], "kind": "criminal" if criminal else "civil",
            "result": case_headline.sentence_label(rec), "order": (rec.get("order_excerpt") or "")[:420],
            "appeal": rec.get("appeal") or {}, "statutes": statutes[:24],
            "persons": rec.get("persons") or {},
            "instance_sentences": [x for x in (rec.get("instance_sentences") or []) if x.get("instance") in (1, 2)][:5],
            "facts": (rec.get("facts_excerpt") or "")[:300],
            "order_span": rec.get("order_span"), "facts_span": rec.get("facts_span"),
            "text_len": rec.get("text_len") or 0,
            "news": news.get(rec["seq"]) or [],
            "title": (rec.get("title") or "")[:120], "court": rec.get("court") or "",
            "case_no": rec.get("case_no") or "", "date": rec.get("decided") or "",
            "instance": rec.get("instance") or 0, "years": y, "suspended": 1 if s.get("suspended") else 0,
            "grade": grade, "crime": crime, "region": rec.get("region") or "",
            "places": [p["name"] if isinstance(p, dict) else str(p) for p in rec.get("places") or []],
            "targets": [t["name"] if isinstance(t, dict) else str(t) for t in rec.get("targets") or []],
            "hl": story["headline"], "sm": story["summary"], "hl_src": story["source"],
        }

    def dedupe(rows: list[list]) -> list[list]:
        seen, out = set(), []
        for r in rows:
            key = (str(r[3]), str(r[1]), r[5])
            if key in seen:
                continue
            seen.add(key)
            out.append(r)
        return out

    cites = cite_table(linked)
    (OUT / "law_cites.json").write_text(json.dumps(cites, ensure_ascii=False, separators=(",", ":")),
                                        encoding="utf-8")
    obs_path = DATA / "observability" / "statutes.json"
    try:
        obs = json.loads(obs_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        obs = {}
    obs["citations"] = {"cases": cites["cases"], "total": cites["citations"], "linked": cites["linked"],
                        "linked_article": cites["linked_article"],
                        "note": "linked=법령까지 확인, linked_article=현행 조문까지 연결",
                        "linked_pct": round(cites["linked"] / cites["citations"] * 100, 1) if cites["citations"] else None}
    obs_path.write_text(json.dumps(obs, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    index_buckets = {k: dedupe(v) for k, v in index_buckets.items()}
    all_rows = dedupe(all_rows)
    for name, rows in index_buckets.items():
        (OUT / "index" / f"{name}.json").write_text(
            json.dumps({"schema": "letslaw.analysis.index.v1", "crime": name, "rows": rows},
                       ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    all_rows.sort(key=lambda r: (-(r[9] or 0), r[4]))
    (OUT / "index" / "all.json").write_text(
        json.dumps({"schema": "letslaw.analysis.index.v1", "crime": "all", "rows": all_rows[:3000],
                    "total": len(all_rows), "note": "형량이 확인된 사건을 선고형 큰 순으로 3,000건까지"},
                   ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    # 모바일 백드롭 시트(세부 범죄·연대)의 오른쪽 건수 — 범죄별 전체 행 기준(all 은 3,000건으로 잘려 있어 버킷 합집합을 쓴다)
    mob_detail_keys = {
        "성범죄": ["성범죄", "성폭력", "강간", "추행"], "상해": ["상해"], "폭행": ["폭행"],
        "치사": ["치사", "사망"], "계약": ["계약", "임대차", "보증금", "매매"], "사기": ["사기"],
        "절도": ["절도"], "교통": ["교통", "음주운전"],
    }

    def mob_counts(rows):
        det: dict[str, int] = defaultdict(int)
        dec: dict[str, int] = defaultdict(int)
        for r in rows:
            hay = f"{r[2]} {r[6]} {r[7]}"
            for k, ks in mob_detail_keys.items():
                if any(x in hay for x in ks):
                    det[k] += 1
            dec[str(r[4])[:3]] += 1
        return {"total": len(rows), "detail": dict(det), "decade": dict(sorted(dec.items()))}

    mob_union = {r[0]: r for rows in index_buckets.values() for r in rows}
    (OUT / "mob_filter_counts.json").write_text(json.dumps({
        "schema": "letslaw.analysis.mob_filter_counts.v1",
        "note": "형량 탐색 모바일 백드롭 시트(세부 범죄·연대)의 건수 — index/<범죄>.json 전체 행 기준",
        "by_crime": {"all": mob_counts(list(mob_union.values())),
                     **{name: mob_counts(rows) for name, rows in index_buckets.items()}},
    }, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    for name, rows in detail_buckets.items():
        (OUT / "detail" / f"{name}.json").write_text(
            json.dumps(rows, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")

    for stale in (OUT / "detail").glob("*.json"):   # 예전 방식(범죄별)으로 만든 파일이 옛 내용으로 남지 않게
        if stale.stem not in detail_buckets:
            stale.unlink()

    reps = rep_sentences(records, chains)
    trends = trend_table(reps)
    chain_map = {c["id"]: c for c in chains}

    featured = {
        "big_changes": [c for c in chains if c["delta"] is not None and abs(c["delta"]) >= 2][:24],
        "long_term": sorted([c for c in chains if any((n["years"] or 0) >= 10 for n in c["nodes"])],
                            key=lambda c: -max((n["years"] or 0) for n in c["nodes"]))[:24],
        "three_instances": [c for c in chains if len({n["instance"] for n in c["nodes"]}) >= 3][:24],
        "life": [c for c in chains if any(n["life"] for n in c["nodes"])][:12],
    }

    # 커버리지 실측
    src = sqlite3.connect(SOURCE_DB)
    total_prec = src.execute("SELECT count(*) FROM lawgo_decisions").fetchone()[0]
    src.close()
    years = sorted({r["year"] for r in records if r["year"]})
    meta = {
        "schema": "letslaw.analysis.meta.v1",
        "generated_at": datetime.now(KST).isoformat(timespec="seconds"),
        "source": "법제처 국가법령정보센터 OPEN API 판례 전문(lawService.do)",
        "total_precedents": total_prec,
        "analysed": len(records),
        "criminal": sum(1 for r in records if r["crime"].get("primary") != CIVIL),
        "with_order": sum(1 for r in records if r.get("has_order")),
        "with_sentence": with_sentence,
        "with_statutes": sum(1 for r in records if r.get("statutes")),
        "with_persons": sum(1 for r in records if any((r.get("persons") or {}).values())),
        "chains": len(chains),
        "chain_nodes": sum(len(c["nodes"]) for c in chains),
        "appeal": appeal_stats(chains),
        "year_min": years[0] if years else None,
        "year_max": years[-1] if years else None,
        "by_crime": dict(facet["crime"].most_common()),
        "note": "건수는 렛츠로가 실제로 받아 구조화한 판례 전문 기준입니다. 판결문에 형량(주문)이 없는 사건(상고기각·파기환송 등)은 형량 통계에서 빠집니다.",
    }
    # 전체 목록(cases.html)이 연도별로 같이 읽는 사건 헤드라인 — seq → [헤드라인, 보도 여부]
    head_dir = OUT / "head"
    head_dir.mkdir(exist_ok=True)
    for year, rows_map in head_by_year.items():
        (head_dir / f"{year}.json").write_text(json.dumps(
            {"schema": "letslaw.analysis.head.v1", "year": year, "items": rows_map},
            ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    meta["with_headline"] = sum(len(v) for v in head_by_year.values())
    (OUT / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    (OUT / "facets.json").write_text(json.dumps({
        "schema": "letslaw.analysis.facets.v1", "generated_at": meta["generated_at"],
        "grades": {g: facet["grade"].get(g, 0) for g in GRADES},
        "crime": dict(facet["crime"].most_common()),
        "place": dict(facet["place"].most_common()),
        "target": dict(facet["target"].most_common()),
        "region": dict(facet["region"].most_common()),
        "decade": dict(sorted(facet["decade"].items())),
        "traffic": dict(facet["traffic"].most_common()),
        "instance": dict(facet["instance"].most_common()),
        "suspended": dict(facet["suspended"].most_common()),
    }, ensure_ascii=False, indent=1), encoding="utf-8")
    chain_buckets: dict[str, list] = defaultdict(list)
    by_id = {r["id"]: r for r in records}
    for c in chains:
        base = by_id.get(c["nodes"][0]["id"]) if c["nodes"] else None
        for n in c["nodes"]:
            node_rec = by_id.get(n["id"])
            if node_rec is None:
                continue
            n["hl"] = case_headline.compose(node_rec, facts_src.get(node_rec["id"]),
                                             news.get(node_rec["seq"]), None)["headline"]
        first = by_id.get(c["nodes"][0]["id"]) if c["nodes"] else None
        if first is not None:
            src = facts_src.get(first["id"], first)
            hl = src.get("hl") or {}
            core, who = hl.get("core") or "", hl.get("who") or ""
            nodes_line = case_headline.chain_line(chain_nodes_for(c))
            news_hit = news.get(first["seq"])
            head = (news_hit[0].get("t") if news_hit else "") or ""
            if not head:
                body = f"{core} {who or '피고인'}".strip() if core else ""
                head = f"{body}, {nodes_line}" if body else nodes_line
            c["hl"] = head[:170]
            # 사실 문장이 없으면 요약은 비운다(제목·노드 막대와 겹치지 않게)
            c["sm"] = case_headline.summary(hl.get("facts") or "", "", nodes_line)[:300] if (hl.get("facts") or "") else ""
            c["hl_src"] = "news" if head == ((news_hit[0].get("t") if news_hit else "") or "") and news_hit else "auto"
        chain_buckets[slug(c["crime"])].append(c)
    for name, rows in chain_buckets.items():
        (OUT / "chains" / f"{name}.json").write_text(json.dumps(
            {"schema": "letslaw.analysis.chains.v1", "crime": name, "chains": rows},
            ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    (OUT / "chains" / "top.json").write_text(json.dumps({
        "schema": "letslaw.analysis.chains.v1", "crime": "all",
        "chains": chains[:160], "total": len(chains)}, ensure_ascii=False, separators=(",", ":")),
        encoding="utf-8")
    (OUT / "chains" / "index.json").write_text(json.dumps({
        "schema": "letslaw.analysis.chains.index.v1", "generated_at": meta["generated_at"],
        "total": len(chains), "counts": {k: len(v) for k, v in chain_buckets.items()}},
        ensure_ascii=False, indent=1), encoding="utf-8")
    (OUT / "trends.json").write_text(json.dumps({
        "schema": "letslaw.analysis.trends.v1", "generated_at": meta["generated_at"],
        "basis": "사건별 대표 심급(1심 우선) 주문의 최고 선고형 · 평균·중앙값은 무기징역(건수로만 표시)과 집행유예를 제외한 유기 실형(finite_n) 기준", "trends": trends}, ensure_ascii=False, indent=1),
        encoding="utf-8")
    (OUT / "featured.json").write_text(json.dumps({
        "schema": "letslaw.analysis.featured.v1", "generated_at": meta["generated_at"], **featured},
        ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps({"analysed": len(records), "with_sentence": with_sentence, "chains": len(chains),
                      "crimes": len(index_buckets), "trend_crimes": len(trends)}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
