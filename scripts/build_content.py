#!/usr/bin/env python3
"""수집 데이터 → 렛츠로 편집 콘텐츠 (data/content.json).

1. topic_precedents : 상황별 대법원 판례. 판례의 참조조문이 상황 안내의 근거 조문과 겹치는지(강한 신호)와
                      사건명·판시사항 키워드(보조 신호)로 점수를 매겨 고른다.
2. lessons          : 매일 하나씩 읽는 판례 수업. 상황 판례 풀에서 쟁점(판시사항) → 판단(판결요지)을 나눠 담는다.
3. briefing         : 이번 주 브리핑. 최근 7일 발의 법안(분야별), 최근 법령해석·헌재 결정, 판례 동기화, 법률 뉴스.
4. sentencing_news  : 언론 보도 판결 통계(뉴스보드 news/cases). 2곳 이상 보도로 교차 확인된 건만 집계에 쓴다.

모든 수치는 원천 레코드를 세어 만든다 (RULE #75). 원천이 비면 빈 값으로 둔다.
"""
from __future__ import annotations

import json
import re
import sys
from collections import Counter, defaultdict
from datetime import datetime, timedelta
from pathlib import Path
from urllib.parse import urlparse

sys.path.insert(0, str(Path(__file__).resolve().parent))
from legal_sources import KST, ROOT, law_key, log, news_cases, parse_refs, prec_archive, sentence_status  # noqa: E402

DATA = ROOT / "data"
PER_TOPIC = 8
# 상황의 핵심어: 사건명·판시사항·판결요지 어디에도 없으면 근거 조문이 겹쳐도 제외 (예: 전세사기 ↔ 일반 투자 사기)
CORE = {
    "jeonse-fraud": r"전세|임차보증금|임대차보증금|깡통|임차인",
    "deposit": r"임대차|임차",
    "commercial-lease": r"상가|권리금|점포",
    "contract-fraud": r"기망|편취|사기",
    "phishing": r"보이스피싱|전기통신금융사기|피싱|대포통장",
    "dismissal": r"해고",
    "wages": r"임금|퇴직금|수당",
    "traffic": r"교통사고|과실비율|음주운전|자동차",
    "noise": r"소음|층간|생활방해|진동",
    "inheritance": r"상속|유류분|유언",
    "defamation": r"명예훼손|모욕",
    "insurance": r"보험",
    "divorce": r"이혼|재산분할|혼인",
    "child-support": r"양육|친권|면접교섭",
    "drunk-driving": r"음주|혈중알코올|주취|술에 취한",
    "assault": r"폭행|상해|정당방위|협박",
    "school-violence": r"학교폭력|가해학생|피해학생",
    "stalking": r"스토킹",
    "domestic-violence": r"가정폭력|피해자보호명령",
    "sex-crime": r"추행|강간|촬영|성폭력|간음",
    "criminal-procedure": r"고소|재정신청|진술거부|변호인",
    "loan": r"대여|차용|소비대차|소멸시효",
    "debt-relief": r"파산|회생|면책",
    "refund": r"청약철회|방문판매|계속거래|위약금|약관",
    "defect": r"하자|누수|공작물",
    "industrial-accident": r"업무상|요양|재해",
    "workplace-bullying": r"괴롭힘|성희롱",
    "medical": r"의료|진료|수술",
    "privacy": r"개인정보",
    "admin-disposition": r"영업정지|과징금|제재|집행정지|제소기간|처분",
    "tax-appeal": r"과세|조세|경정|세액|심판청구",
}
LESSON_DAYS = 28


def read(name, default):
    try:
        return json.loads((DATA / name).read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return default


def clip(s: str, n: int) -> str:
    s = re.sub(r"\s+", " ", s or "").strip()
    return s if len(s) <= n else s[: n - 1].rstrip() + "…"


def split_points(s: str) -> list[str]:
    """'[1] … [2] …' 형식을 항목별로 나눈다."""
    parts = [p.strip(" /\n") for p in re.split(r"\[\d+\]", s or "") if p.strip(" /\n")]
    return parts or ([s.strip()] if s and s.strip() else [])


def fmt_date(d: str) -> str:
    d = (d or "").replace(".", "-").replace(" ", "")
    m = re.match(r"(\d{4})-?(\d{1,2})-?(\d{1,2})", d)
    return f"{m.group(1)}-{int(m.group(2)):02d}-{int(m.group(3)):02d}" if m else d


# ----------------------------------------------------------------------------- 1. 상황별 판례
MIN_SUPREME = 6  # 대법원 판례가 이보다 적은 상황은 하급심(고등·지방법원) 판례로 6건까지 채운다


def topic_precedents(topics, arch):
    pool = [p for p in arch if p["issue"] or p["gist"]]
    for p in pool:
        if not p["issue"]:
            p["issue"] = p["gist"]
        if not p["gist"]:
            p["gist"] = p["issue"]
    sc = pool
    for p in sc:
        p["_refs"] = {(law_key(l), a) for l, a in parse_refs(p["refs"])}
        p["_laws"] = {l for l, _ in p["_refs"]}
    out, used_total = {}, Counter()
    for t in topics:
        arts = {(law_key(s["law"]), s["art"]) for s in t.get("statutes", [])}
        for f in t.get("facts", []):
            m = re.match(r"^(.*?)\s*(제\d+조(?:의\d+)?)$", f.get("basis", ""))
            if m:
                arts.add((law_key(m.group(1)), m.group(2)))
        laws = {l for l, _ in arts}
        kws = [k for k in t.get("keywords", []) if len(k) >= 2]
        core = re.compile(CORE.get(t["id"], "."))
        scored = []
        for p in sc:
            if not core.search(p["case_name"] + p["issue"]):
                continue
            hit_art = len(arts & p["_refs"])
            hit_law = len(laws & p["_laws"])
            name_kw = [k for k in kws if k in p["case_name"]]
            issue_kw = [k for k in kws if k in p["issue"]]
            score = hit_art * 5 + min(hit_law, 2) + len(name_kw) * 3 + min(len(issue_kw), 3)
            # 근거 조문이 겹치거나, 사건명·판시사항 모두에 주제어가 있어야 채택
            if hit_art or (name_kw and issue_kw):
                scored.append((score, p["date"], p, sorted({*name_kw, *issue_kw})))
        scored.sort(key=lambda x: (x[0], x[1]), reverse=True)
        supreme = [x for x in scored if x[2]["court"] == "대법원"]
        lower = [x for x in scored if x[2]["court"] != "대법원" and x[0] >= 5]  # 하급심은 근거 조문 일치 이상만
        chosen = supreme[:PER_TOPIC]
        if len(chosen) < MIN_SUPREME:
            chosen += lower[: max(0, 6 - len(chosen))]
        picks = []
        for score, _, p, kw in chosen:
            used_total[p["id"]] += 1
            picks.append({
                "id": p["id"], "case_no": p["case_no"], "case_name": p["case_name"], "court": p["court"],
                "date": fmt_date(p["date"]), "type": p["case_type"],
                "issue": clip(split_points(p["issue"])[0], 180),
                "gist": clip(split_points(p["gist"])[0], 260),
                "refs": [{"law": l, "art": a} for l, a in parse_refs(p["refs"])][:4],
                "match": {"score": score, "articles": sorted(f"{l} {a}" for l, a in arts & p["_refs"])[:3], "keywords": kw[:4]},
                "url": p["url"],
            })
        out[t["id"]] = {"count_matched": len(supreme), "count_lower": len(lower),
                        "lower_filled": sum(1 for x in chosen if x[2]["court"] != "대법원"), "items": picks}
        log("topic", t["id"], "supreme", len(supreme), "lower", len(lower), "picked", len(picks))
    return out, {p["id"]: p for p in sc if p["court"] == "대법원"}


# ----------------------------------------------------------------------------- 2. 판례 수업
def _lesson_card(p, tid, name, day):
    return {
        "date": day, "topic": tid, "topic_name": name.get(tid, ""),
        "id": p["id"], "case_no": p["case_no"], "case_name": p["case_name"], "court": p["court"],
        "decided": fmt_date(p["date"]), "type": p["case_type"],
        "issues": [clip(x, 220) for x in split_points(p["issue"])][:3],
        "holdings": [clip(x, 420) for x in split_points(p["gist"])][:3],
        "refs": [{"law": l, "art": a} for l, a in parse_refs(p["refs"])][:6],
        "ref_cases": re.findall(r"\d{2,4}[가-힣]{1,3}\d+", p["ref_cases"] or "")[:4],
        "url": p["url"],
    }


def lessons(tp, by_id, topics, today):
    """하루 한 건 판례 수업. 이미 소개한 판례는 data/lesson_log.json 에 날짜와 함께 고정되어
    다시 나오지 않는다. 지난 날짜는 기록 그대로, 오늘부터는 아직 소개하지 않은 판례를 상황별로 번갈아 배정."""
    name = {t["id"]: t["name"] for t in topics}
    log_ = read("lesson_log.json", {"served": {}})
    served = log_.setdefault("served", {})  # date -> {"id","topic"}
    used = {v["id"] for v in served.values()}
    # 후보: 상황별 판례를 순위대로 번갈아 (대법원만)
    cands, seen = [], set()
    for rank in range(PER_TOPIC):
        for tid, v in tp.items():
            if rank < len(v["items"]):
                it = v["items"][rank]
                if it["court"] == "대법원" and it["id"] in by_id and it["id"] not in seen:
                    seen.add(it["id"])
                    cands.append((tid, it["id"]))
    fresh = [c for c in cands if c[1] not in used]
    # 모두 소개했으면 가장 오래전에 소개한 판례부터 다시
    if len(fresh) < LESSON_DAYS:
        order = sorted(served.items())
        fresh += [(v["topic"], v["id"]) for _, v in order if v["id"] in by_id and (v["topic"], v["id"]) not in fresh]
    out, fi = [], 0
    for i in range(LESSON_DAYS):
        day = (today + timedelta(days=i - 6)).strftime("%Y-%m-%d")  # 지난 6일 + 오늘 + 앞으로 3주
        if day in served and served[day]["id"] in by_id:
            v = served[day]
            out.append(_lesson_card(by_id[v["id"]], v["topic"], name, day))
            continue
        while fi < len(fresh) and any(o["id"] == fresh[fi][1] for o in out):
            fi += 1
        if fi >= len(fresh):
            break
        tid, pid = fresh[fi]
        fi += 1
        out.append(_lesson_card(by_id[pid], tid, name, day))
        if day == today.strftime("%Y-%m-%d"):  # 실제로 보여 준 날만 기록
            served[day] = {"id": pid, "topic": tid}
    log_["notice"] = "하루 한 건 판례 수업으로 소개한 판례 기록. 지난 날짜는 바꾸지 않는다."
    log_["count"] = len(served)
    (DATA / "lesson_log.json").write_text(json.dumps(log_, ensure_ascii=False, indent=1), encoding="utf-8")
    return out


def mark_new(tp, arch, today):
    """판례가 원장에 처음 들어온 날을 data/precedent_seen.json 에 남겨 '새 판례'를 표시한다.
    첫 실행은 기준선(baseline)으로 기록해 기존 판례를 새 판례로 오인하지 않는다."""
    path = DATA / "precedent_seen.json"
    day = today.strftime("%Y-%m-%d")
    first_run = not path.exists()
    seen = read("precedent_seen.json", {"baseline": day, "first_seen": {}})
    fs = seen.setdefault("first_seen", {})
    added = 0
    for p in arch:
        if p["id"] not in fs:
            fs[p["id"]] = seen["baseline"] if first_run else day
            added += 0 if first_run else 1
    week_ago = (today - timedelta(days=7)).strftime("%Y-%m-%d")
    def is_new(pid):
        d = fs.get(pid, "")
        return d > seen["baseline"] and d >= week_ago
    for v in tp.values():
        for it in v["items"]:
            it["new"] = is_new(it["id"])
        v["new_this_week"] = sum(1 for it in v["items"] if it["new"])
    seen["updated_at"] = day
    path.write_text(json.dumps(seen, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    new_week = [p for p in arch if is_new(p["id"])]
    return {"added_today": added, "new_this_week": len(new_week),
            "new_supreme_this_week": sum(1 for p in new_week if p["court"] == "대법원"), "baseline": seen["baseline"]}


# ----------------------------------------------------------------------------- 3. 이번 주 브리핑
def briefing(today):
    bills = read("korean_bills_live.json", {}).get("bills", [])
    lawgo = read("korean_lawgo_live.json", {})
    feeds = read("linked_feeds.json", {})
    since = (today - timedelta(days=7)).strftime("%Y-%m-%d")
    week = [b for b in bills if (b.get("propose_dt") or "") >= since]
    by_dom = Counter(b.get("domain") or "기타" for b in week)
    by_day = Counter(b["propose_dt"] for b in week)
    days = [(today - timedelta(days=d)).strftime("%Y-%m-%d") for d in range(6, -1, -1)]
    expc = sorted(lawgo.get("interpretations_recent", []), key=lambda x: fmt_date(x.get("reply_date")), reverse=True)
    detc = sorted(lawgo.get("constitutional_recent", []), key=lambda x: fmt_date(x.get("judgment_date")), reverse=True)
    news = feeds.get("news", {})
    items = news.get("items", []) if isinstance(news, dict) else news
    cname = {c["id"]: c["name"] for c in read("legal_concepts.json", {"concepts": []})["concepts"]}
    concept_c = Counter(c for n in items for c in (n.get("concepts") or []) if isinstance(c, str))
    if not concept_c:
        concept_c = Counter((c.get("name") if isinstance(c, dict) else c) for n in items for c in (n.get("concepts") or []))
    return {
        "range": [since, today.strftime("%Y-%m-%d")],
        "bills": {
            "count": len(week), "total_tracked": len(bills),
            "by_domain": by_dom.most_common(8),
            "by_day": [[d, by_day.get(d, 0)] for d in days],
            "top": [{"name": b["bill_name"], "proposer": b.get("proposer"), "date": b["propose_dt"], "domain": b.get("domain"),
                     "committee": b.get("committee"), "url": b.get("detail_link")} for b in sorted(week, key=lambda b: b["propose_dt"], reverse=True)[:6]],
        },
        "interpretations": [{"title": clip(x.get("title"), 140), "requester": x.get("requester"), "date": fmt_date(x.get("reply_date")),
                             "domain": x.get("domain"), "url": x.get("official_url")} for x in expc[:5]],
        "constitutional": [{"name": x.get("case_name"), "case_no": x.get("case_number"), "date": fmt_date(x.get("judgment_date")),
                            "category": x.get("category"), "url": x.get("official_url")} for x in detc[:5]],
        "sync": {"archive_totals": lawgo.get("archive_totals", {}), "recent": lawgo.get("recent_synced_counts", {}),
                 "updated_at": lawgo.get("updated_at")},
        "news_concepts": [[cname.get(k, k), v] for k, v in concept_c.most_common(8) if k],
        "news_count": len(items),
    }


# ----------------------------------------------------------------------------- 4. 보도 판결 통계
def sentencing_news(cases):
    def corroborated(c):
        doms = {urlparse(u).netloc.replace("www.", "") for u in c.get("sources") or [] if u}
        return len(doms) >= 2  # cross_validate.py news_cases 와 같은 기준

    rows = defaultdict(lambda: {"n": 0, "corroborated": 0, "prison": [], "suspended": 0, "acquitted": 0, "fine": 0, "out_of_bounds": 0})
    for c in cases:
        ch = c.get("charge") or "기타"
        if ch == "기타":
            continue
        r = rows[ch]
        r["n"] += 1
        if not corroborated(c):
            continue
        r["corroborated"] += 1
        if c.get("acquitted"):
            r["acquitted"] += 1
        elif c.get("suspended"):
            r["suspended"] += 1
        elif c.get("fine"):
            r["fine"] += 1
        elif c.get("sentenceMonths"):
            st = sentence_status(ch, c["sentenceMonths"])
            if st == "exceeds":
                # 법정형 상한을 넘는 형량 = 죄명 분류·숫자 판독 오류 → 집계에서 뺀다 (cross_validate news_case_bounds)
                r["out_of_bounds"] += 1
                r["corroborated"] -= 1
            else:
                r["prison"].append(c["sentenceMonths"])
    out = []
    for ch, r in rows.items():
        k = r["corroborated"]
        decided = len(r["prison"]) + r["suspended"] + r["acquitted"] + r["fine"]
        if k < 5 or decided < 5:  # 형량을 읽지 못한 보도만 있으면 그래프에서 뺀다
            continue
        pr = sorted(r["prison"])
        out.append({
            "charge": ch, "reported": r["n"], "corroborated": k,
            "prison": len(pr), "suspended": r["suspended"], "acquitted": r["acquitted"], "fine": r["fine"],
            "median_months": pr[len(pr) // 2] if pr else None,
            "excluded": r["out_of_bounds"],
        })
    out.sort(key=lambda x: x["corroborated"], reverse=True)
    months = sorted({c["_month"] for c in cases})
    total = sum(1 for c in cases if (c.get("charge") or "기타") != "기타")
    return {"months": months, "total_reported": total, "total_corroborated": sum(x["corroborated"] for x in out),
            "excluded_out_of_bounds": sum(r["out_of_bounds"] for r in rows.values()),
            "rule": "서로 다른 언론사 2곳 이상이 보도한 판결만 집계, 법정형 상한을 넘는 형량(외국 판결·죄명 오분류)은 제외", "rows": out[:10]}


def main():
    today = datetime.now(KST).replace(hour=0, minute=0, second=0, microsecond=0)
    topics = read("topics.json", {"topics": []})["topics"]
    arch = prec_archive()
    tp, by_id = topic_precedents(topics, arch)
    growth = mark_new(tp, arch, today)
    out = {
        "schema": "letslaw.content.v1",
        "generated_at": datetime.now(KST).isoformat(timespec="seconds"),
        "sources": {
            "precedent_archive": {"records": len(arch), "supreme_with_summary": len(by_id),
                                  "via": "렛츠로 공식 법률 원장 · 법제처 판례 원문", **growth},
        },
        "topic_precedents": tp,
        "lessons": lessons(tp, by_id, topics, today),
        "briefing": briefing(today),
        "sentencing_news": sentencing_news(news_cases(2)),
    }
    (DATA / "content.json").write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    log("content.json", "lessons", len(out["lessons"]), "bills/week", out["briefing"]["bills"]["count"],
        "charges", len(out["sentencing_news"]["rows"]))


if __name__ == "__main__":
    main()
