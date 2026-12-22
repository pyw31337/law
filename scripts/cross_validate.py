#!/usr/bin/env python3
"""렛츠 생태계 데이터 교차검증 → data/cross_validation.json

검증 항목 (각 항목은 실제로 읽은 레코드만 센다 · RULE #75)
 1. 렛츠로 편집 콘텐츠의 법령 인용 ↔ 법령 원문(legalize-kr, 법제처 미러): 법령·조문 존재, 조문 제목 일치
 2. 상황 안내 핵심 숫자 ↔ 근거 조문 본문: 숫자·기간 표현이 실제로 조문에 있는지
 3. 렛츠인슈 보험금 분쟁 사례가 인용한 대법원 사건번호 ↔ 법제처 판례 아카이브
 4. 렛츠인슈 판례 교차링크 ↔ 판례 아카이브 (사건번호·선고일·법원 일치)
 5. 렛츠로 최근 판례 ↔ 판례 아카이브 (동기화 무결성)
 6. 렛츠로 검색 색인 ↔ 원천 파일 건수
 7. 렛츠로 인물 연결 ↔ 렛츠피플 프로필 · 뉴스보드 기사 속 인물
 8. 뉴스보드 법률 기사 연결 품질 · 언론 보도 판결의 복수 보도 교차 확인
 9. 서비스별 출처 없는 지표 점검 (렛츠인슈·렛츠피플·뉴스보드)
"""
from __future__ import annotations

import hashlib
import json
import re
import sys
from collections import Counter
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from legal_sources import (KST, ROOT, appendix, mirror_index, cached, law_key, log, news_cases,  # noqa: E402
                           norm_title, parse_refs, prec_archive, sentence_cap, sentence_status, statute)

DATA = ROOT / "data"
DEV = ROOT.parent


def read(name, default):
    p = DATA / name
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else default


def sibling(rel: str, url: str):
    p = DEV / rel
    if p.exists():
        try:
            return json.loads(p.read_text(encoding="utf-8"))
        except Exception:  # noqa: BLE001
            pass
    raw = cached("siblings/" + rel.replace("/", "_"), url)
    try:
        return json.loads(raw) if raw else None
    except Exception:  # noqa: BLE001
        return None


# 불일치(오류)와 달리 '확인 불가'는 원천이 하나뿐이거나 근거가 없어 판정할 수 없는 상태다
UNVERIFIED = {"single_source", "not_in_archive", "unsourced_metric", "in_attachment"}


def check(cid, title, services, method, items, ok_key="ok"):
    passed = sum(1 for i in items if i.get("status") == ok_key)
    na = sum(1 for i in items if i.get("status") == "n/a")
    unver = [i for i in items if i.get("status") in UNVERIFIED]
    flagged = [i for i in items if i.get("status") not in (ok_key, "n/a") and i.get("status") not in UNVERIFIED]
    return {
        "id": cid, "title": title, "services": services, "method": method,
        "total": len(items) - na, "passed": passed, "flagged": len(flagged), "unverified": len(unver), "skipped": na,
        "items": flagged[:40] + unver[:20] + [i for i in items if i.get("status") == ok_key][:max(0, 30 - len(flagged) - min(len(unver), 20))],
    }


# ----------------------------------------------------------------------------- 1 · 2 법령 인용
def statute_status(law: str, art: str, expect_title: str = "") -> dict:
    st = statute(law)
    base = {"law": law, "art": art, "expect": expect_title}
    if st is None:
        idx = mirror_index()
        if idx is not None and law_key(law) not in idx:
            return {**base, "status": "n/a", "reason": "not_mirrored", "note": "법령 원문 미러 수록 범위 밖 — 법제처 링크로만 안내"}
        return {**base, "status": "law_missing", "note": "법령 원문 미러에서 찾지 못함"}
    a = st["articles"].get(art)
    eff = st["meta"].get("시행일자", "")
    if a is None:
        return {**base, "status": "article_missing", "note": "조문 번호 없음", "effective": eff}
    if re.match(r"^\s*삭제", a["text"]) or a["title"] == "" and "삭제" in a["text"][:20]:
        return {**base, "status": "article_deleted", "note": "삭제된 조문", "effective": eff}
    actual = a["title"]
    if expect_title and norm_title(expect_title) not in norm_title(actual) and norm_title(actual) not in norm_title(expect_title):
        return {**base, "status": "title_mismatch", "actual": actual, "note": f"원문 제목 ‘{actual}’", "effective": eff}
    return {**base, "status": "ok", "actual": actual, "effective": eff}


SPECIAL_TOKENS = {
    "익일 0시": [["다음날", "다음 날"]],
    "1.5 : 1": [["5할"]],
    "1/2": [["2분의1", "2분의 1"]],
    "5%": [["20분의1", "100분의5", "100분의 5", "5퍼센트", "5%"]],
    "0.03%": [["0.03퍼센트", "0.03%"]],
    "20km/h": [["20킬로미터", "매시20", "시속20"]],
    "1개월·3년": [["1월", "1개월"], ["3년"]],
    "1회·2년": [["1회"], ["2년"]],
    "5억": [["5억"]],
    "50억+": [["50억"]],
    "5억+": [["5억"]],
    "3기": [["3기"]],
}
NUM_RE = re.compile(r"\d+(?:\.\d+)?\s*(?:억|천만|백만|만|년|개월|월|일|시간)")


def fact_tokens(fact: dict) -> list[list[str]] | None:
    n = fact.get("n", "")
    if n in SPECIAL_TOKENS:
        groups = [list(g) for g in SPECIAL_TOKENS[n]]
    elif db := re.fullmatch(r"(\d+(?:\.\d+)?)\s*dB", n):   # 표에는 단위 없이 숫자만 적는다
        groups = [[db.group(1)]]
    else:
        m = NUM_RE.findall(n)
        if not m:
            return None
        groups = [[t.replace(" ", "")] for t in m]
    for t in NUM_RE.findall(fact.get("sub", "")):
        t = t.replace(" ", "")
        groups.append([t, t.replace("천만", "천만원").replace("억", "억원")])
    for g in groups:  # 법령은 '6개월'을 '6월'로 쓰는 경우가 많다
        for t in list(g):
            if t.endswith("개월"):
                g.append(t[:-2] + "월")
    groups += EXTRA_TOKENS.get(fact.get("sub", ""), [])
    return groups


# 조문이 숫자를 다른 방식으로 적는 경우 (예: 5억 + 2억 범위 상향 = 최대 7억)
SUB_ALIASES = {"7억": ["2억원의범위에서"]}
EXTRA_TOKENS: dict[str, list] = {}


def in_appendix(group: list, text: str) -> bool:
    """표 안의 숫자 대조. '39'가 '139'나 '2039'의 일부로 걸리지 않게 앞뒤 숫자를 막는다."""
    text = re.sub(r"\s+", " ", text)
    return any(re.search(rf"(?<![\d.]){re.escape(t)}(?![\d.]*\d)", text) for t in group)


def fact_status(topic_id: str, i: int, fact: dict) -> dict:
    basis = fact.get("basis", "")
    m = re.match(r"^(.*?)\s*(제\d+조(?:의\d+)?)$", basis)
    base = {"topic": topic_id, "idx": i, "n": fact.get("n"), "label": fact.get("label"), "basis": basis}
    groups = fact_tokens(fact)
    if groups is None:
        return {**base, "status": "n/a", "note": "숫자 표현이 아님"}
    if not m:
        # 조문 번호 없이 시행령·규칙 이름만 적은 근거: 그 법령 전문에서 숫자를 찾는다 (조문 단위보다 약한 대조)
        if not re.search(r"(법|령|규칙)$", basis.strip()):
            return {**base, "status": "n/a", "note": "법령이 아닌 근거(기관 안내 등)"}
        st = statute(basis.strip())
        if not st:
            idx = mirror_index()
            return {**base, "status": "n/a" if idx is not None else "basis_missing", "note": "법령 원문 미러에서 찾지 못함"}
        text = re.sub(r"\s+", "", st.get("body", ""))
        missing = [g[0] for g in groups if not any(re.sub(r"\s+", "", t) in text for t in g)]
        if missing and "별표" in text and st.get("attachments"):
            for item in appendix(basis.strip(), st["meta"].get("시행일자", "")):
                if all(in_appendix(g, item["text"]) for g in groups):
                    return {**base, "status": "ok", "scope": "appendix", "note": f"별표 ‘{item['title']}’ 본문에서 대조"}
            return {**base, "status": "in_attachment", "missing": missing,
                    "note": f"기준이 별표(‘{st['attachments'][0][:30]}’) PDF에 있어 본문 대조 불가 — 원문 별표 확인 필요",
                    "url": st["meta"].get("출처", "")}
        if missing:
            return {**base, "status": "number_not_in_article", "missing": missing, "note": "법령 전문에서 " + ", ".join(missing) + " 표현을 찾지 못함"}
        return {**base, "status": "ok", "scope": "fulltext", "note": "조문 번호 없이 법령 전문에서 대조"}
    st = statute(m.group(1))
    a = st and st["articles"].get(m.group(2))
    idx = mirror_index()
    if st is None and idx is not None and law_key(m.group(1)) not in idx:
        return {**base, "status": "n/a", "reason": "not_mirrored", "note": "법령 원문 미러 수록 범위 밖"}
    if not a:
        return {**base, "status": "basis_missing", "note": "근거 조문을 찾지 못함"}
    text = a["text"]
    # 같은 법의 다른 조문을 끌어 쓰는 경우(예: '제6조제1항 전단의 기간') 그 조문 본문까지 본다
    for ref in set(re.findall(r"(?<![「」\w])제(\d+)조(?:의(\d+))?", a["text"])):
        key = f"제{ref[0]}조" + (f"의{ref[1]}" if ref[1] else "")
        if key != m.group(2) and key in st["articles"]:
            text += "\n" + st["articles"][key]["text"]
    text = re.sub(r"\s+", "", text)
    for g in groups:
        for t in list(g):
            g.extend(SUB_ALIASES.get(t, []))
    missing = [g[0] for g in groups if not any(re.sub(r"\s+", "", t) in text for t in g)]
    if missing:
        return {**base, "status": "number_not_in_article", "missing": missing, "note": "조문 본문에서 " + ", ".join(missing) + " 표현을 찾지 못함 (시행령 위임·다른 표현 가능성)"}
    return {**base, "status": "ok"}


# ----------------------------------------------------------------------------- 개정 감지
WATCH = None  # data/statute_watch.json 경로 (main 에서 설정)


def _fingerprint(a: dict) -> str:
    norm = re.sub(r"<[^>]*>|\s+", "", (a.get("title", "") + "|" + a.get("text", "")))
    return hashlib.sha256(norm.encode()).hexdigest()[:16]


def amendment_watch(refs: dict) -> list[dict]:
    today = datetime.now(KST).strftime("%Y-%m-%d")
    watch = read("statute_watch.json", {"articles": {}})
    changes = read("statute_changes.json", {"events": []})
    arts = watch.setdefault("articles", {})
    events = changes.setdefault("events", [])
    for (law, art), v in sorted(refs.items()):
        st = statute(law)
        a = st and st["articles"].get(art)
        if not a:
            continue
        key = f"{law_key(law)}|{art}"
        fp = _fingerprint(a)
        cur = {"sha": fp, "title": a["title"], "law_effective": st["meta"].get("시행일자", ""),
               "excerpt": re.sub(r"\s+", " ", a["text"])[:400]}
        prev = arts.get(key)
        if prev and prev.get("sha") != fp:
            events.append({
                "id": f"{key}|{today}", "detected": today, "law": law, "art": art,
                "used_in": sorted(set(v["used_in"]))[:6], "status": "open",
                "before": {k: prev.get(k) for k in ("title", "law_effective", "excerpt")},
                "after": {k: cur[k] for k in ("title", "law_effective", "excerpt")},
                "url": f"https://www.law.go.kr/법령/{law_key(law)}/{art}",
            })
            cur["last_changed"] = today
        arts[key] = {**(prev or {"first_seen": today}), **cur, "checked": today}
    watch["updated_at"] = today
    (DATA / "statute_watch.json").write_text(json.dumps(watch, ensure_ascii=False, indent=1), encoding="utf-8")
    changes["notice"] = "인용 조문 원문이 바뀐 기록. 편집자가 콘텐츠를 확인·수정한 뒤 status 를 'reviewed' 로 바꾸고 reviewed_at·note 를 적는다."
    (DATA / "statute_changes.json").write_text(json.dumps(changes, ensure_ascii=False, indent=1), encoding="utf-8")
    items = []
    for e in events[-200:]:
        if e.get("status") == "reviewed":
            items.append({"law": e["law"], "art": e["art"], "status": "ok", "note": f"{e['detected']} 개정 감지 → 검토 완료"})
        else:
            items.append({"law": e["law"], "art": e["art"], "status": "amended_unreviewed", "url": e.get("url"),
                          "note": f"{e['detected']} 원문 변경 감지 — 인용한 콘텐츠({', '.join(e['used_in'][:3])}) 확인 필요"})
    # 지문이 저장된 조문은 '변경 없음'으로 센다
    open_keys = {f"{law_key(e['law'])}|{e['art']}" for e in events if e.get("status") != "reviewed"}
    for key, w in arts.items():
        if key not in open_keys and w.get("checked") == today and not w.get("last_changed"):
            items.append({"law": key.split("|")[0], "art": key.split("|")[1], "status": "ok", "note": f"{w.get('first_seen')}부터 변경 없음"})
    return items


# ----------------------------------------------------------------------------- main
def main():
    topics = read("topics.json", {"topics": []})["topics"]
    concepts = read("legal_concepts.json", {"concepts": []})["concepts"]
    rules = read("contract_clause_rules.json", {"rules": []}).get("rules", [])
    lawgo = read("korean_lawgo_live.json", {})
    bills = read("korean_bills_live.json", {})
    index = read("search_index.json", {"items": []})
    linked = read("linked_feeds.json", {})
    checks = []

    # 1. 법령 인용
    refs: dict[tuple, dict] = {}
    for t in topics:
        for s in t.get("statutes", []):
            refs.setdefault((s["law"], s["art"]), {"title": s.get("title", ""), "used_in": []})["used_in"].append(f"상황:{t['name']}")
        for f in t.get("facts", []):
            m = re.match(r"^(.*?)\s*(제\d+조(?:의\d+)?)$", f.get("basis", ""))
            if m:
                refs.setdefault((m.group(1), m.group(2)), {"title": "", "used_in": []})["used_in"].append(f"숫자:{t['name']}")
    for c in concepts:
        for s in c.get("statutes", []):
            refs.setdefault((s["law"], s["art"]), {"title": s.get("title", ""), "used_in": []})["used_in"].append(f"용어:{c['name']}")
    for r in rules:
        for law, art in parse_refs(r.get("basis", "")):
            refs.setdefault((law, art), {"title": "", "used_in": []})["used_in"].append(f"계약서:{r.get('name')}")
    st_items = []
    for (law, art), v in sorted(refs.items()):
        res = statute_status(law, art, v["title"])
        res["used_in"] = sorted(set(v["used_in"]))[:6]
        st_items.append(res)
    checks.append(check("statute_refs", "편집 콘텐츠의 법령 인용 ↔ 법령 원문", ["렛츠로"],
                        "상황 안내·법률 용어·계약서 규칙이 인용한 법령과 조문을 법제처 법령 원문 미러(legalize-kr)에서 찾아 조문 존재와 제목을 대조", st_items))
    log("statute refs", len(st_items))

    # 1-b. 개정 감지: 인용 조문의 원문 지문(SHA-256)이 지난 실행과 달라지면 '검토 대기'로 올린다.
    #      사람이 data/statute_changes.json 의 status 를 'reviewed' 로 바꾸기 전까지 불일치로 남는다.
    am_items = amendment_watch(refs)
    checks.append(check("statute_amendments", "인용 조문 개정 감지 ↔ 편집 검토", ["렛츠로"],
                        "인용한 조문의 본문·제목 지문을 매일 저장해 두고, 원문이 바뀌면 개정 사실과 바뀐 문장을 기록해 편집자가 확인할 때까지 표시", am_items))

    # 2. 핵심 숫자
    f_items = [fact_status(t["id"], i, f) for t in topics for i, f in enumerate(t.get("facts", []))]
    checks.append(check("topic_facts", "상황 안내 핵심 숫자 ↔ 근거 조문 본문", ["렛츠로"],
                        "상황별 큰 숫자(기간·금액·횟수)가 근거로 적은 조문 본문에 실제로 나오는지 문자열로 대조", f_items))

    # 2-b. 법률 용어 설명 속 법정형·기간
    PEN_RE = re.compile(r"(\d+(?:천\d+백|천|백)?(?:만|억)?\s*(?:년|개월|일|만\s*원|억\s*원|천만\s*원|백만\s*원))\s*(?:이하|이상|이내)")
    cp_items = []
    for c in concepts:
        toks = [re.sub(r"\s+", "", t) for t in PEN_RE.findall(c.get("plain", ""))]
        base = {"concept": c["name"], "id": c["id"], "claims": toks}
        if not toks or not c.get("statutes"):
            cp_items.append({**base, "status": "n/a"})
            continue
        text = ""
        for s_ in c["statutes"]:
            st = statute(s_["law"])
            a = st and st["articles"].get(s_["art"])
            if a:
                text += a["text"]
        if not text:
            cp_items.append({**base, "status": "n/a", "note": "인용 조문 원문 없음"})
            continue
        text = re.sub(r"\s+", "", text)
        alt = lambda t: [t, t.replace("만원", "만"), t.replace("개월", "월")]
        miss = [t for t in toks if not any(x in text for x in alt(t))]
        cp_items.append({**base, "status": "number_not_in_article" if miss else "ok", **({"missing": miss, "note": "용어 설명의 " + ", ".join(miss) + " 이(가) 인용 조문에 없음 — 개정 여부 확인"} if miss else {})})
    checks.append(check("concept_numbers", "법률 용어 설명의 법정형·기간 ↔ 인용 조문", ["렛츠로", "뉴스보드"],
                        "뉴스 해설에 붙는 법률 용어 설명에서 ‘N년 이하’·‘N천만 원 이하’ 같은 표현을 뽑아 함께 인용한 조문 본문과 대조", cp_items))

    # 판례 아카이브
    arch = prec_archive()
    by_no: dict[str, list] = {}
    by_id = {}
    for p in arch:
        by_no.setdefault(p["case_no"], []).append(p)
        by_id[p["id"]] = p
    arch_years = sorted({p["date"][:4] for p in arch if p["date"]})

    # 3. 렛츠인슈 인용 사건번호
    matrix = sibling("insu/data/claim_examination_matrix.json", "https://pyw31337.github.io/insu/data/claim_examination_matrix.json") or {}
    case_re = re.compile(r"(\d{4})\s?(다|도|두|누|므|스|마|카|후)\s?(\d{2,6})")
    i_items = []
    for s in matrix.get("claim_scenarios", []):
        text = " ".join(str(s.get(k, "")) for k in ("insurer_denial_logic", "winning_defense_strategy", "policy_clause"))
        for m in case_re.finditer(text):
            no = "".join(m.groups())
            hit = by_no.get(no)
            base = {"case_no": no, "scenario": s.get("issue_name"), "scenario_id": s.get("rule_id")}
            if hit:
                h = hit[0]
                i_items.append({**base, "status": "ok", "court": h["court"], "case_name": h["case_name"], "date": h["date"], "url": h["url"], "issue": h["issue"][:200]})
            elif int(m.group(1)) < int(arch_years[0] if arch_years else 2017) - 1:
                i_items.append({**base, "status": "n/a", "note": f"판례 아카이브 범위({arch_years[0] if arch_years else '-'}년 선고~) 밖이라 확인 불가"})
            else:
                i_items.append({**base, "status": "not_in_archive", "note": "아카이브 기간 안이지만 사건번호를 찾지 못함 (오기·미공개 판결 가능성)"})
    checks.append(check("insu_case_refs", "렛츠인슈 분쟁 사례 인용 판례 ↔ 법제처 판례 아카이브", ["렛츠인슈", "뉴스보드", "렛츠로"],
                        "보험금 분쟁 사례 본문의 대법원 사건번호를 뉴스보드가 동기화한 법제처 판례 아카이브에서 찾아 존재·사건명·선고일 확인", i_items))

    # 4. 렛츠인슈 판례 교차링크
    intel = sibling("insu/data/insu_live_intel.json", "https://pyw31337.github.io/insu/data/insu_live_intel.json") or {}
    x_items = []
    for p in ((intel.get("law_crosslinks") or {}).get("precedents") or []):
        a = by_id.get(p.get("id"))
        base = {"id": p.get("id"), "case_no": p.get("case_number"), "case_name": p.get("case_name")}
        if not a:
            x_items.append({**base, "status": "not_in_archive", "note": "아카이브에 같은 판례 ID 없음"})
            continue
        diffs = [k for k, (x, y) in {"사건번호": (p.get("case_number", "").replace(" ", ""), a["case_no"]), "선고일": (p.get("judgment_date"), a["date"]), "법원": (p.get("court"), a["court"])}.items() if x != y]
        x_items.append({**base, "status": "mismatch" if diffs else "ok", "note": "불일치: " + ", ".join(diffs) if diffs else ""})
    checks.append(check("insu_crosslinks", "렛츠인슈 판례 교차링크 ↔ 판례 아카이브", ["렛츠인슈", "뉴스보드"],
                        "렛츠인슈가 연결한 판례의 사건번호·선고일·법원을 아카이브 원장과 필드 단위로 대조", x_items))

    # 5. 렛츠로 최근 판례 ↔ 아카이브
    l_items = []
    for p in lawgo.get("precedents_recent", []):
        a = by_id.get(p["id"])
        base = {"id": p["id"], "case_no": p.get("case_number"), "case_name": p.get("case_name")}
        if not a:
            l_items.append({**base, "status": "not_in_archive"})
            continue
        diffs = [k for k, (x, y) in {"사건번호": (p.get("case_number", "").replace(" ", ""), a["case_no"]), "선고일": (p.get("judgment_date"), a["date"]), "사건명": (p.get("case_name"), a["case_name"])}.items() if x != y]
        l_items.append({**base, "status": "mismatch" if diffs else "ok", "note": ", ".join(diffs)})
    checks.append(check("law_sync", "렛츠로 최근 판례 ↔ 판례 아카이브", ["렛츠로", "뉴스보드"],
                        "렛츠로 화면에 쓰는 최근 판례 120건이 원장과 같은 사건번호·선고일·사건명인지 대조", l_items))

    # 6. 검색 색인 ↔ 원천 건수
    by_t = Counter(i.get("t") for i in index.get("items", []))
    src_counts = {
        "prec": len(lawgo.get("precedents_recent", [])), "detc": len(lawgo.get("constitutional_recent", [])),
        "expc": len(lawgo.get("interpretations_recent", [])), "bill": len(bills.get("bills", [])),
        "guide": len(read("curated_guides.json", {}).get("precedents", [])),
    }
    c_items = [{"type": k, "index": by_t.get(k, 0), "source": v, "status": "ok" if by_t.get(k, 0) == v else "count_mismatch"} for k, v in src_counts.items()]
    checks.append(check("index_counts", "검색 색인 ↔ 원천 파일 건수", ["렛츠로"], "검색 색인의 유형별 건수가 원천 JSON 레코드 수와 같은지 대조", c_items))

    # 7. 인물 연결
    p_items = []
    news_by_id = {n["id"]: n for n in (linked.get("news") or {}).get("items", [])}
    for p in (linked.get("people") or {}).get("items", []):
        pid = p["id"]
        b = format(sum(ord(ch) for ch in pid) % 64, "02x")
        shard = sibling(f"people/data/profiles/{b}.json", f"https://pyw31337.github.io/people/data/profiles/{b}.json") or {}
        prof = (shard.get("profiles") or {}).get(pid)
        base = {"id": pid, "name": p["name"]}
        if not prof:
            p_items.append({**base, "status": "profile_missing", "note": "렛츠피플 프로필 샤드에 없음"})
            continue
        if prof.get("name") != p["name"]:
            p_items.append({**base, "status": "name_mismatch", "note": f"프로필 이름 ‘{prof.get('name')}’"})
            continue
        in_news = [nid for nid in p.get("news", []) if p["name"] in (" ".join(news_by_id.get(nid, {}).get("entities", [])) + news_by_id.get(nid, {}).get("title", "") + news_by_id.get(nid, {}).get("summary", ""))]
        if not in_news:
            p_items.append({**base, "status": "not_in_article", "note": "연결된 기사에서 이름을 찾지 못함"})
            continue
        p_items.append({**base, "status": "ok", "role": prof.get("primary_role", "")})
    checks.append(check("people_links", "렛츠로 인물 연결 ↔ 렛츠피플 프로필 · 뉴스보드 기사", ["렛츠로", "렛츠피플", "뉴스보드"],
                        "기사 속 인물의 렛츠피플 ID가 실제 프로필로 이어지고 이름이 같으며 연결한 기사에 실제로 등장하는지 확인", p_items))

    # 8. 뉴스 연결 · 보도 판결
    n_items = []
    titles = Counter(n["title"] for n in news_by_id.values())
    for n in news_by_id.values():
        st = "ok"
        note = ""
        if not n.get("url", "").startswith("http"):
            st, note = "no_url", "원문 링크 없음"
        elif titles[n["title"]] > 1:
            st, note = "duplicate", "같은 제목 중복"
        elif not n.get("concepts"):
            st, note = "no_concept", "법률 쟁점 없음"
        n_items.append({"id": n["id"], "title": n["title"][:60], "press": n.get("press"), "status": st, "note": note})
    checks.append(check("news_links", "뉴스보드 법률 기사 연결", ["뉴스보드", "렛츠로"], "원문 링크·중복·쟁점 연결 여부 확인", n_items))

    cases = news_cases(2)
    nc_items = [{"id": c.get("id"), "charge": c.get("charge"), "reports": c.get("reports", 0), "date": c.get("date"),
                 "status": "ok" if len(set(re.sub(r'^https?://([^/]+).*', r'\1', u) for u in c.get('sources', []))) >= 2 else "single_source",
                 "note": "" if (c.get("reports") or 0) >= 2 else "한 언론사 보도만 있음"} for c in cases]
    checks.append(check("news_cases", "언론 보도 판결 ↔ 복수 언론사 교차 확인", ["뉴스보드"],
                        "뉴스보드가 기사에서 뽑은 선고 결과가 두 곳 이상의 언론사 보도로 확인되는지 점검", nc_items))

    b_items = []
    for c in cases:
        m_ = c.get("sentenceMonths")
        if not m_ or c.get("suspended") or c.get("acquitted") or c.get("fine") or (c.get("charge") or "기타") == "기타":
            continue
        cap = sentence_cap(c.get("charge"))
        ok_ = sentence_status(c.get("charge"), m_) != "exceeds"
        b_items.append({"id": c.get("id"), "charge": c.get("charge"), "months": m_, "cap": cap, "date": c.get("date"),
                        "url": c.get("url"), "status": "ok" if ok_ else "exceeds_statutory_max",
                        **({} if ok_ else {"note": (f"보도 형량 {m_}개월(50년 초과) — 외국 법원 판결이거나 판독 오류" if m_ > 600 else f"{c.get('charge')} 보도 형량 {m_}개월 > 법정형 기준 상한 {cap}개월 — 여러 죄명 기사의 대표 죄명 오분류 가능") + " (통계에서 제외)"})})
    checks.append(check("news_case_bounds", "보도 판결 형량 ↔ 죄명별 법정형 상한", ["뉴스보드", "렛츠로"],
                        "뉴스보드가 기사에서 읽은 실형 개월 수가 그 죄명의 법정형 상한(특수·경합 가중 포함, 유기징역 최대 50년)을 넘는지 대조", b_items))

    # 9. 출처 없는 지표 점검
    a_items = []
    for s in matrix.get("claim_scenarios", []):
        v = str(s.get("success_rate_eval", ""))
        if re.search(r"\d+\s*%", v) and not any(k in s for k in ("source", "sources", "evidence", "basis_url")):
            a_items.append({"service": "렛츠인슈", "file": "claim_examination_matrix.json", "field": "success_rate_eval", "id": s.get("rule_id"), "value": v[:80], "status": "unsourced_metric", "note": "수령 가능성 %에 산출 근거·출처 필드 없음"})
    trending = sibling("people/data/trending_people.json", "https://pyw31337.github.io/people/data/trending_people.json") or []
    for p in trending if isinstance(trending, list) else []:
        if any(k in p for k in ("trend_score", "sparkline", "change_rate")) and not any(k in p for k in ("source", "sources", "measured_at", "generated_at")):
            a_items.append({"service": "렛츠피플", "file": "trending_people.json", "field": "trend_score·sparkline·change_rate", "id": p.get("id"), "value": f"{p.get('name')} {p.get('trend_score')} {p.get('change_rate')}", "status": "unsourced_metric", "note": "화제도·추이 수치에 측정 시각·출처 없음"})
    spot = sibling("people/data/spotlight.json", "https://pyw31337.github.io/people/data/spotlight.json") or {}
    for l in spot.get("leads", [])[:20]:
        ok = bool(l.get("why_url")) and bool(l.get("at"))
        a_items.append({"service": "렛츠피플", "file": "spotlight.json", "field": "headlines·outlets", "id": l.get("profile_id"), "value": f"{l.get('name')} {l.get('headlines')}건", "status": "ok" if ok else "unsourced_metric", "note": "" if ok else "근거 기사 링크·시각 없음"})
    for n in list(news_by_id.values())[:30]:
        a_items.append({"service": "뉴스보드", "file": "today/archive", "field": "mentions", "id": n["id"], "value": f"{n.get('mentions')}건", "status": "ok" if n.get("url") else "unsourced_metric", "note": ""})
    checks.append(check("service_audit", "서비스별 출처 없는 지표 점검", ["렛츠인슈", "렛츠피플", "뉴스보드"],
                        "수치 필드에 측정 시각·출처·근거 링크가 함께 있는지 점검 (RULE #75 실측 원칙)", a_items))

    # 화면용 조회 맵
    lookup = {
        "statutes": {f"{law_key(i['law'])}|{i['art']}": {"s": i["status"], "t": i.get("actual", ""), "e": i.get("effective", "")} for i in st_items},
        "facts": {f"{i['topic']}|{i['idx']}": i["status"] for i in f_items},
        "insu_cases": {i["case_no"]: {"s": i["status"], "name": i.get("case_name", ""), "date": i.get("date", ""), "court": i.get("court", ""), "url": i.get("url", "")} for i in i_items},
    }
    total = sum(c["total"] for c in checks)
    passed = sum(c["passed"] for c in checks)
    out = {
        "schema": "letslaw.cross_validation.v1",
        "generated_at": datetime.now(KST).isoformat(timespec="seconds"),
        "sources": {
            "statutes": "legalize-kr (법제처 국가법령정보센터 법령 미러)",
            "precedent_archive": f"뉴스보드 legal 브랜치 · 법제처 판례 {len(arch):,}건 ({arch_years[0] if arch_years else '-'}~{arch_years[-1] if arch_years else '-'})",
            "news_cases": f"뉴스보드 언론 보도 판결 {len(cases)}건",
        },
        "summary": {"checks": len(checks), "records": total, "passed": passed, "flagged": sum(c["flagged"] for c in checks),
                    "unverified": sum(c["unverified"] for c in checks)},
        "corrections": read("corrections.json", {"items": []}).get("items", []),
        "checks": checks,
        "lookup": lookup,
    }
    # 날짜별 요약 이력 — 품질이 좋아지는지 나빠지는지 추세로 본다 (같은 날 재실행은 덮어씀)
    hist = read("validation_history.json", {"days": []})
    day = datetime.now(KST).strftime("%Y-%m-%d")
    entry = {"date": day, **out["summary"],
             "checks": {c["id"]: [c["passed"], c["flagged"], c.get("unverified", 0)] for c in checks},
             "source_records": {"precedent_archive": len(arch), "news_cases": len(cases)}}
    days = [d for d in hist.get("days", []) if d.get("date") != day] + [entry]
    hist = {"schema": "letslaw.validation_history.v1", "days": days[-400:]}
    (DATA / "validation_history.json").write_text(json.dumps(hist, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    out["history"] = [{k: d.get(k) for k in ("date", "records", "passed", "flagged", "unverified")} for d in days[-60:]]
    (DATA / "cross_validation.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    for c in checks:
        log(f"{c['id']:16} total={c['total']:4} ok={c['passed']:4} flagged={c['flagged']:3} unverified={c['unverified']:4} skipped={c['skipped']}")


if __name__ == "__main__":
    main()
