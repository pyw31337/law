#!/usr/bin/env python3
"""렛츠 생태계 연동 피드 생성 → data/linked_feeds.json

- 뉴스보드(today.json + 최근 아카이브)에서 법률 관련 기사만 골라
  · 기사 속 법률 용어(legal_concepts.json)를 찾아 붙이고
  · 렛츠로 검색 색인(search_index.json)에서 관련 판례·결정을 연결한다.
- 기사 속 인물을 렛츠피플 인물 ID·사진과 연결한다.
- 렛츠인슈 보험금 분쟁 사례에서 인용한 대법원 사건번호와 교차 판례를 모은다.

원천 우선순위: 이웃 저장소(../news, ../people, ../insu) 로컬 파일 → 각 서비스 GitHub Pages.
수치는 모두 실제로 읽은 레코드 수로만 기록한다 (RULE #75).
"""
from __future__ import annotations

import json
from urllib.parse import urlparse
import re
import sys
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
DEV = ROOT.parent
KST = timezone(timedelta(hours=9))

NEWS_BASE = "https://pyw31337.github.io/news/data"
PEOPLE_BASE = "https://pyw31337.github.io/people"
INSU_BASE = "https://pyw31337.github.io/insu"
ARCHIVE_DAYS = 21
UA = {"User-Agent": "letslaw-linker/1.0"}

LEGAL_RE = re.compile(
    r"판결|재판|기소|구속|영장|헌재|헌법재판|대법원|대법|소송|전세사기|검찰|공소청|중수청|경찰 수사|피의자|피고인|"
    r"징역|벌금|선고|위헌|과징금|손해배상|고소|고발|송치|압수수색|항소|상고|무죄|유죄|집행유예|탄핵|"
    r"혐의|입건|체포|법원|형사|민사|소송|배상|중대재해|신상공개"
)
NOISE_RE = re.compile(r"야구|축구|배구|농구|골프|드라마 속|예능|컴백|열애")


def log(*a):
    print("[linked]", *a, file=sys.stderr)


def fetch_json(url: str, timeout: int = 40):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))


def load_local_or_remote(local: Path, url: str):
    if local.exists():
        try:
            return json.loads(local.read_text(encoding="utf-8")), f"local:{local.relative_to(DEV)}"
        except Exception as e:  # noqa: BLE001
            log("local read failed", local, e)
    try:
        return fetch_json(url), url
    except Exception as e:  # noqa: BLE001
        log("remote fetch failed", url, e)
        return None, None


def read(name: str, default):
    p = DATA / name
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else default


# --------------------------------------------------------------------------- news
def best_link(item: dict) -> tuple[str, str]:
    """Prefer a direct publisher/naver link over Google RSS redirectors."""
    url, press = item.get("url") or "", item.get("press") or ""
    if "news.google.com" in url:
        for s in item.get("sources") or []:
            if s.get("url") and "news.google.com" not in s["url"]:
                return s["url"], s.get("press") or press
    return url, press


def hires_image(url: str) -> str:
    """네이버 뉴스 이미지는 `?type=nf70_70`(70px 썸네일)·`w800` 등 축소본 주소로 온다.
    히어로처럼 넓게 쓰는 곳에서 깨지지 않도록 원본 쪽(w1200)으로 바꾼다. 다른 호스트는 그대로 둔다."""
    try:
        u = urlparse(url)
    except Exception:
        return url
    host = u.hostname or ""
    if host in ("imgnews.pstatic.net", "mimgnews.pstatic.net") and u.path.startswith("/image/"):
        return f"https://imgnews.pstatic.net{u.path}?type=w1200"
    return url


def best_image(item: dict) -> str:
    img = item.get("image") or item.get("img") or ""
    if img:
        return hires_image(img)
    for s in item.get("sources") or []:
        if s.get("img"):
            return hires_image(s["img"])
    return ""


def collect_news():
    pool, src = [], []
    today = None
    try:
        today = fetch_json(f"{NEWS_BASE}/today.json", timeout=60)
        src.append(f"{NEWS_BASE}/today.json")
    except Exception as e:  # noqa: BLE001
        log("today.json fetch failed", e)
    if today:
        d = today.get("date")
        for it in today.get("issues") or []:
            pool.append((d, "issue", it))
        for sec, items in (today.get("sections") or {}).items():
            for it in items if isinstance(items, list) else []:
                pool.append((d, sec, it))
        for it in today.get("more") or []:
            pool.append((d, "more", it))
    try:
        days = fetch_json(f"{NEWS_BASE}/archive/index.json")[:ARCHIVE_DAYS]
    except Exception as e:  # noqa: BLE001
        log("archive index failed", e)
        days = []
    for d in days:
        if today and d == today.get("date"):
            continue
        try:
            a = fetch_json(f"{NEWS_BASE}/archive/{d}.json")
        except Exception as e:  # noqa: BLE001
            log("archive day failed", d, e)
            continue
        src.append(f"{NEWS_BASE}/archive/{d}.json")
        for it in a.get("issues") or []:
            pool.append((d, "issue", it))
    return pool, src, (today or {}).get("updated")


def norm_title(t: str) -> str:
    t = re.sub(r"\[[^\]]*\]|\([^)]*\)|[“”\"'‘’…·,.!?]", " ", t)
    return re.sub(r"\s+", "", t)[:18]


# --------------------------------------------------------------------------- concepts
def compile_concepts(concepts):
    out = []
    for c in concepts:
        out.append((c, re.compile(c["match"]), re.compile(c["need"]) if c.get("need") else None))
    return out


def find_concepts(text: str, compiled) -> list[str]:
    ids = []
    for c, rx, need in compiled:
        if rx.search(text) and (need is None or need.search(text)):
            ids.append(c["id"])
    return ids


def related_items(index_items, kws: list[str], limit=4, prefer=("prec", "detc")):
    if not kws:
        return []
    scored = []
    for it in index_items:
        if it.get("t") not in ("prec", "detc", "expc", "bill"):
            continue
        hay = f"{it.get('title','')} {it.get('snip','')}"
        n = sum(hay.count(k) for k in kws)
        if n:
            bonus = 2 if it["t"] in prefer else 0
            scored.append((n + bonus, it.get("date", ""), it["id"]))
    scored.sort(key=lambda x: (x[0], x[1]), reverse=True)
    return [s[2] for s in scored[:limit]]


# --------------------------------------------------------------------------- people
def people_bucket(pid: str) -> str:
    return format(sum(ord(ch) for ch in pid) % 64, "02x")


def load_people_lookup():
    labels, src = load_local_or_remote(DEV / "people/data/qid_labels.json", f"{PEOPLE_BASE}/data/qid_labels.json")
    if not labels:  # GitHub Pages에 배포되지 않는 파일 → 저장소 원본
        labels, src = load_local_or_remote(Path("/nonexistent"), "https://raw.githubusercontent.com/pyw31337/people/main/data/qid_labels.json")
    if not labels:
        return {}, None
    inv: dict[str, list[tuple[str, int]]] = {}
    for qid, v in labels.items():
        name = v.get("name") if isinstance(v, dict) else v
        if not name or len(name) < 2:
            continue
        sl = v.get("sitelinks", 0) if isinstance(v, dict) else 0
        inv.setdefault(name, []).append((qid, sl))
    return inv, src


PUBLIC_ROLE = re.compile(r"정치|공무원|관료|판사|검사|변호사|법조|군인|장관|의원|대통령|총리|언론|목사|신학|외교|행정")
BIZ_ROLE = re.compile(r"기업|경영|사업가|businessperson|entrepreneur")
ENT_ROLE = re.compile(r"배우|가수|singer|actor|actress|recording|아이돌|방송인|사회자|코미디|모델|래퍼|뮤지컬")


def pick_person(cands, news_item):
    """같은 이름 동명이인 중 기사 맥락에 맞는 인물만 고른다. 애매하면 연결하지 않는다."""
    text = news_item["title"] + news_item["summary"]
    ent_ctx = news_item["section"] in ("연예",) or bool(re.search(r"배우|가수|뮤지컬|아이돌|아나운서|방송인|연예", text))
    biz_ctx = bool(re.search(r"회장|창업|그룹|기업|대표이사|의장", text))
    scored = []
    for qid, sl in cands:
        prof = people_profile("wd-" + qid)
        if not prof:
            continue
        role = " ".join(str(prof.get(k, "")) for k in ("primary_role", "description", "category_kr", "primary_org"))
        is_pub, is_ent, is_biz = bool(PUBLIC_ROLE.search(role)), bool(ENT_ROLE.search(role)), bool(BIZ_ROLE.search(role))
        if ent_ctx:
            fit = is_ent and not is_pub
        elif biz_ctx:
            fit = (is_biz or is_pub) and not is_ent
        else:
            fit = is_pub and not is_ent
        if fit:
            scored.append((sl, qid, prof))
    if not scored:
        return None
    scored.sort(reverse=True)
    return scored[0]


_shards: dict[str, dict] = {}


def people_profile(pid: str):
    b = people_bucket(pid)
    if b not in _shards:
        data, _ = load_local_or_remote(DEV / f"people/data/profiles/{b}.json", f"{PEOPLE_BASE}/data/profiles/{b}.json")
        _shards[b] = (data or {}).get("profiles", {}) if data else {}
    return _shards[b].get(pid)


# --------------------------------------------------------------------------- insu
CASE_NO_RE = re.compile(r"(?:대법원\s*)?(\d{2,4}\s?(?:다|도|두|누|므|스|마|카|후|헌[가-힣]{1,2})\s?\d{2,6})")


def collect_insu(index_by_no):
    matrix, src1 = load_local_or_remote(DEV / "insu/data/claim_examination_matrix.json", f"{INSU_BASE}/data/claim_examination_matrix.json")
    intel, src2 = load_local_or_remote(DEV / "insu/data/insu_live_intel.json", f"{INSU_BASE}/data/insu_live_intel.json")
    scenarios = []
    for s in (matrix or {}).get("claim_scenarios") or []:
        text = " ".join(str(s.get(k, "")) for k in ("insurer_denial_logic", "winning_defense_strategy", "policy_clause"))
        nos = []
        for m in CASE_NO_RE.finditer(text):
            no = m.group(1).replace(" ", "")
            if no not in nos:
                nos.append(no)
        scenarios.append({
            "id": s.get("rule_id"),
            "category": s.get("category"),
            "issue": s.get("issue_name"),
            "years": s.get("target_years"),
            "denial": s.get("insurer_denial_logic"),
            "clause": s.get("policy_clause"),
            "docs": (s.get("required_documents") or [])[:3],
            "cases": [{"no": n, "url": f"https://www.law.go.kr/LSW/precSc.do?query={n}", "in_index": n in index_by_no} for n in nos],
        })
    precs = []
    for p in ((intel or {}).get("law_crosslinks") or {}).get("precedents") or []:
        precs.append({k: p.get(k) for k in ("id", "case_name", "case_number", "judgment_date", "court", "official_url")})
    return {
        "source": [x for x in (src1, src2) if x],
        "scenario_count": len(scenarios),
        "scenarios": scenarios,
        "precedents": precs,
        "notice": "렛츠인슈 보험금 분쟁 사례와 렛츠로 판례 원장을 연결했습니다. 사건번호는 국가법령정보센터 검색으로 확인하세요.",
    }


# --------------------------------------------------------------------------- main
def main():
    concepts = read("legal_concepts.json", {"concepts": []})["concepts"]
    topics = read("topics.json", {"topics": []})["topics"]
    index = read("search_index.json", {"items": []})
    items = index.get("items") or []
    index_by_no = {it.get("no"): it["id"] for it in items if it.get("no")}
    compiled = compile_concepts(concepts)
    concept_by_id = {c["id"]: c for c in concepts}

    pool, news_src, news_updated = collect_news()
    log("news pool", len(pool))
    seen, news = set(), []
    for date, sec, it in pool:
        title = (it.get("title") or "").strip()
        if not title or not LEGAL_RE.search(title) or NOISE_RE.search(title):
            continue
        key = norm_title(title)
        if key in seen:
            continue
        seen.add(key)
        summary = it.get("summary")
        summary = summary[0] if isinstance(summary, list) and summary else (summary or it.get("lead") or "")
        text = f"{title} {summary}"
        cids = find_concepts(text, compiled)
        if not cids:
            continue
        url, press = best_link(it)
        kws = []
        for cid in cids:
            kws += concept_by_id[cid].get("search", [])
        tps = [t["id"] for t in topics if any(k in text for k in t["keywords"][:4])]
        news.append({
            "id": "news:" + (it.get("id") or key),
            "date": date,
            "time": it.get("time") or "",
            "title": title,
            "summary": summary[:220],
            "url": url,
            "press": press,
            "image": best_image(it),
            "section": sec,
            "score": round(float(it.get("score") or 0), 1),
            "mentions": it.get("mentions") or it.get("related") or 0,
            "entities": (it.get("entities") or [])[:4],
            "concepts": cids[:4],
            "topics": tps[:2],
            "related": related_items(items, kws, 4),
        })
    news.sort(key=lambda n: (n["date"], 1 if n["image"] else 0, n["score"]), reverse=True)
    news = news[:60]
    log("legal news", len(news))

    # people ↔ legal news
    inv, people_src = load_people_lookup()
    people: dict[str, dict] = {}
    for n in news:
        names = list(n["entities"])
        for name in names:
            cands = inv.get(name)
            if not cands:
                continue
            hit = pick_person(cands, n)
            if not hit:
                continue
            pid = "wd-" + hit[1]
            prof = hit[2]
            p = people.setdefault(pid, {
                "id": pid,
                "name": name,
                "role": prof.get("primary_role") or prof.get("description") or "",
                "org": prof.get("primary_org") or "",
                "category": prof.get("category_kr") or "",
                "photo": prof.get("photo_url") or prof.get("photo_webp") or "",
                "profile_url": f"{PEOPLE_BASE}/person.html?id={pid}",
                "news": [],
                "concepts": [],
            })
            if n["id"] not in p["news"]:
                p["news"].append(n["id"])
            for c in n["concepts"]:
                if c not in p["concepts"]:
                    p["concepts"].append(c)
            n.setdefault("people", []).append(pid)
    people_list = sorted(people.values(), key=lambda p: (len(p["news"]), bool(p["photo"])), reverse=True)[:16]
    log("people linked", len(people_list))

    insu = collect_insu(index_by_no)
    log("insu scenarios", insu["scenario_count"], "precedents", len(insu["precedents"]))

    # topic ↔ index counts (실측)
    topic_counts = {}
    for t in topics:
        kws = t["keywords"]
        c = {"prec": 0, "detc": 0, "expc": 0, "bill": 0, "news": 0}
        for it in items:
            if it.get("t") in c and any(k in f"{it.get('title','')} {it.get('snip','')}" for k in kws):
                c[it["t"]] += 1
        c["news"] = sum(1 for n in news if t["id"] in n["topics"])
        topic_counts[t["id"]] = c

    out = {
        "schema": "letslaw.linked_feeds.v1",
        "generated_at": datetime.now(KST).isoformat(timespec="seconds"),
        "news": {
            "label": "뉴스보드",
            "site": "https://pyw31337.github.io/news/",
            "updated_at": news_updated,
            "source_files": len(news_src),
            "pool_size": len(pool),
            "count": len(news),
            "items": news,
        },
        "people": {
            "label": "렛츠피플",
            "site": f"{PEOPLE_BASE}/",
            "source": people_src,
            "count": len(people_list),
            "items": people_list,
        },
        "insu": insu,
        "topic_counts": topic_counts,
    }
    (DATA / "linked_feeds.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    log("wrote data/linked_feeds.json")


if __name__ == "__main__":
    main()
