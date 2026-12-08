#!/usr/bin/env python3
"""scripts/build_global_crimes.py — 세계 범죄·판결 사례 볼거리 (RULE #78).

위키백과 분류(한국어: 대한민국의 살인·성범죄·사기 사건 / 영어: Murder trials)에서
사건 문서를 모아, 위키데이터의 국가·발생일·공용 이미지(P18)와 위키백과 요약을 붙인다.
이미지는 위키미디어 공용(자유 라이선스) 파일만 쓰고, 출처와 라이선스 고지를 함께 넣는다.

출력: `data/analysis/global_crimes.json`
"""
from __future__ import annotations

import json
import re
import time
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

KST = timezone(timedelta(hours=9))
ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "analysis" / "global_crimes.json"
UA = {"User-Agent": "LetsLaw/1.0 (+https://pyw31337.github.io/law/)"}

KO_CATEGORIES = [
    "분류:대한민국의 살인 사건",
    "분류:대한민국의 성범죄 사건",
    "분류:대한민국의 사기 사건",
    "분류:미해결 살인 사건",
]
EN_CATEGORIES = [
    "Category:Murder trials",
    "Category:Criminal trials",
]


def api(base: str, params: dict) -> dict:
    params = {**params, "format": "json", "formatversion": "2"}
    url = base + "?" + urllib.parse.urlencode(params)
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=40) as resp:
        return json.loads(resp.read().decode("utf-8", "replace"))


def category_pages(base: str, cat: str, limit: int = 120) -> list[str]:
    out, cont = [], {}
    while len(out) < limit:
        data = api(base, {"action": "query", "list": "categorymembers", "cmtitle": cat,
                          "cmlimit": "100", "cmtype": "page", **cont})
        out += [m["title"] for m in data.get("query", {}).get("categorymembers", [])]
        cont = data.get("continue") or {}
        if not cont:
            break
    return out[:limit]


def page_info(base: str, titles: list[str]) -> dict:
    out = {}
    for i in range(0, len(titles), 20):
        chunk = titles[i: i + 20]
        data = api(base, {"action": "query", "prop": "extracts|pageprops|pageimages",
                          "exintro": "1", "explaintext": "1", "exsentences": "4",
                          "titles": "|".join(chunk)})
        for page in data.get("query", {}).get("pages", []):
            out[page.get("title")] = page
        time.sleep(0.2)
    return out


def entities(ids: list[str]) -> dict:
    out = {}
    for i in range(0, len(ids), 40):
        chunk = ids[i: i + 40]
        data = api("https://www.wikidata.org/w/api.php",
                   {"action": "wbgetentities", "ids": "|".join(chunk),
                    "props": "sitelinks|claims|labels|descriptions",
                    "languages": "ko|en", "sitefilter": "kowiki|enwiki"})
        out.update(data.get("entities", {}))
        time.sleep(0.2)
    return out


def claim_value(entity: dict, prop: str) -> str:
    for c in (entity.get("claims", {}).get(prop) or []):
        v = c.get("mainsnak", {}).get("datavalue", {}).get("value")
        if isinstance(v, dict) and v.get("id"):
            return v["id"]
        if isinstance(v, dict) and v.get("time"):
            return v["time"]
        if isinstance(v, str):
            return v
    return ""


def main() -> int:
    items: dict[str, dict] = {}
    ko_pages = []
    for cat in KO_CATEGORIES:
        try:
            ko_pages += category_pages("https://ko.wikipedia.org/w/api.php", cat)
        except Exception as exc:
            print(f"[warn] {cat}: {exc}")
    en_pages = []
    for cat in EN_CATEGORIES:
        try:
            en_pages += category_pages("https://en.wikipedia.org/w/api.php", cat, limit=60)
        except Exception as exc:
            print(f"[warn] {cat}: {exc}")

    ko_pages = list(dict.fromkeys(ko_pages))[:150]
    en_pages = list(dict.fromkeys(en_pages))[:80]
    print(f"[global] ko {len(ko_pages)} · en {len(en_pages)}")

    ko_info = page_info("https://ko.wikipedia.org/w/api.php", ko_pages)
    en_info = page_info("https://en.wikipedia.org/w/api.php", en_pages)
    qids = {}
    for title, page in list(ko_info.items()) + list(en_info.items()):
        qid = (page.get("pageprops") or {}).get("wikibase_item")
        if qid:
            qids[qid] = qid
    ents = entities(list(qids))
    print(f"[global] qids {len(ents)}")

    country_ids = {}
    for qid, ent in ents.items():
        c = claim_value(ent, "P17")
        if c:
            country_ids[c] = c
    countries = entities(list(country_ids)) if country_ids else {}
    label = lambda qid: ((countries.get(qid) or {}).get("labels", {}).get("ko") or {}).get("value") \
        or ((countries.get(qid) or {}).get("labels", {}).get("en") or {}).get("value") or ""

    def add(title: str, page: dict, lang: str) -> None:
        qid = (page.get("pageprops") or {}).get("wikibase_item") or ""
        ent = ents.get(qid, {})
        ko_link = (ent.get("sitelinks", {}).get("kowiki") or {}).get("title")
        extract = (page.get("extract") or "").strip()
        if lang == "en" and ko_link and ko_link in ko_info:
            extract = (ko_info[ko_link].get("extract") or extract).strip()
            title = ko_link
        if not extract or len(extract) < 80:
            return
        if lang == "ko" and "사건" not in title:
            return          # 분류에 딸려 온 인물·종교 단체 문서는 사건이 아니다
        ko_label = ((ent.get("labels", {}).get("ko") or {}).get("value") or "").strip()
        image = ""
        p18 = claim_value(ent, "P18")
        if p18:
            image = "https://commons.wikimedia.org/wiki/Special:FilePath/" + urllib.parse.quote(p18.replace(" ", "_")) + "?width=640"
        if not image:
            src_page = ko_info.get(title) or page
            thumb = (src_page.get("thumbnail") or {}).get("source") or ""
            if "/wikipedia/commons/" in thumb:      # 공용(자유 라이선스) 파일만
                image = thumb
        date = claim_value(ent, "P585")
        year = date[1:5] if date else ""      # 없으면 첫 문장에서만 찾는다(생년을 사건 연도로 쓰지 않는다)
        if not year:
            m = re.search(r"(1[89]\d{2}|20\d{2})", extract[:160])
            year = m.group(1) if m else ""
        country = label(claim_value(ent, "P17"))
        if not country and "대한민국" in title:
            country = "대한민국"
        key = qid or f"{lang}:{title}"
        if key in items:
            return
        items[key] = {
            "id": key,
            "title": title,
            "title_en": page.get("title") if (lang == "en" and not ko_link) else "",
            "ko_label": ko_label if (lang == "en" and not ko_link) else "",
            "lang": "ko" if (lang == "ko" or ko_link) else "en",
            "year": year,
            "country": country,
            "summary": re.sub(r"\s+", " ", extract)[:600],
            "image": image,
            "image_credit": "위키미디어 공용" if image else "",
            "wikipedia": f"https://ko.wikipedia.org/wiki/{urllib.parse.quote(title.replace(' ', '_'))}" if (lang == "ko" or ko_link)
                          else f"https://en.wikipedia.org/wiki/{urllib.parse.quote(title.replace(' ', '_'))}",
            "license": "CC BY-SA 4.0 (위키백과)",
        }

    for title, page in ko_info.items():
        add(title, page, "ko")
    for title, page in en_info.items():
        add(title, page, "en")

    rows = sorted(items.values(), key=lambda r: (r["year"] or "0000"), reverse=True)
    (OUT.parent).mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps({
        "schema": "letslaw.global_crimes.v1",
        "generated_at": datetime.now(KST).isoformat(timespec="seconds"),
        "source": "한국어·영어 위키백과 분류 + 위키데이터(국가·발생일·공용 이미지)",
        "license_note": "요약은 위키백과 CC BY-SA 4.0, 이미지는 위키미디어 공용 파일만 사용",
        "count": len(rows), "items": rows}, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps({"count": len(rows), "with_image": sum(1 for r in rows if r["image"])}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
