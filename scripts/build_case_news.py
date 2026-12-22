#!/usr/bin/env python3
"""scripts/build_case_news.py — 판례에 실제 뉴스 보도를 붙인다 (RULE #78).

구글 뉴스 RSS 에 **사건번호**(예: `"2014고합180"`)를 넣으면, 사건번호를 본문에 적은
보도가 나온다. 세월호 선장 1심(2014고합180)으로 시험했을 때 법률신문·연합뉴스 기사가
그대로 걸렸다. 이 스크립트는 그 방식으로 사건별 보도 3~4건을 모아 캐시한다.

- 대상: 형량이 확인된 사건(선고형 큰 순) → 심급 체인 사건. `--limit` 으로 하루 처리량 제한.
- 캐시: `data/analysis/news_cache.json` (사건번호 → 결과). 없으면 다시 부르지 않는다.
- 출력: `data/analysis/news.json` {items: {판례 seq: [{t,u,d,s}]}}
- 응답이 없거나 사건번호로 걸리는 보도가 없으면 비워 둔다(억지로 붙이지 않는다).
"""
from __future__ import annotations

import argparse
import json
import re
import sqlite3
import sys
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone, timedelta
from email.utils import parsedate_to_datetime
from pathlib import Path

KST = timezone(timedelta(hours=9))
ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
OUT = DATA / "analysis"
CACHE_PATH = OUT / "news_cache.json"
UA = {"User-Agent": "Mozilla/5.0 (LetsLaw; +https://pyw31337.github.io/law/)"}


def load_json(path: Path, default):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return default


def rss(query: str, timeout: int = 20) -> list[dict] | None:
    """구글 뉴스 RSS 한 번. 차단(429/503)이면 20초 쉬고 한 번만 다시 본다.

    같은 IP가 짧은 간격으로 몰아치면 429/503이 오기 때문에 호출 간격은 3.5초 이상을 지킨다
    차단·접속 오류면 None(확인 못 함), 정상 응답인데 보도가 없으면 [].
    (2026-12-08 실측: 4초 간격 12회 중 1회 429, 0.9초 간격에서는 50회 부근에서 차단).
    """
    url = "https://news.google.com/rss/search?" + urllib.parse.urlencode(
        {"q": query, "hl": "ko", "gl": "KR", "ceid": "KR:ko"})
    for attempt in range(2):
        try:
            raw = urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=timeout).read()
            root = ET.fromstring(raw)
            break
        except Exception as exc:  # noqa: BLE001 — 차단·일시 오류는 '확인 못 함'으로 돌려준다
            code = getattr(exc, "code", None)
            if attempt == 0 and code in (429, 500, 502, 503, 504):
                time.sleep(20)
                continue
            return None
    out = []
    for item in root.findall(".//item")[:8]:
        title = (item.findtext("title") or "").strip()
        link = (item.findtext("link") or "").strip()
        pub = item.findtext("pubDate") or ""
        try:
            dt = parsedate_to_datetime(pub).astimezone(KST)
            iso = dt.strftime("%Y-%m-%d")
        except (TypeError, ValueError):
            iso = ""
        source = ""
        src_el = item.find("source")
        if src_el is not None and (src_el.text or "").strip():
            source = src_el.text.strip()
        else:
            m = re.search(r"\s-\s([^-]{2,30})$", title)
            source = m.group(1).strip() if m else ""
        if " - " in title and source:
            title = title[: title.rfind(" - ")]
        if title and link:
            out.append({"t": title[:160], "u": link, "d": iso, "s": source[:30]})
    return out


def candidates(limit: int, min_years: float) -> list[tuple[str, str, str, float]]:
    import case_store
    rows = []
    for seq, rec in case_store.load_all().items():
        years = (rec.get("sentence") or {}).get("years") or 0
        if years >= min_years and rec.get("case_no"):
            rows.append((rec.get("id") or f"prec:{seq}", rec["case_no"], rec.get("decided") or "", years))
    rows.sort(key=lambda r: (-r[3], r[2]), reverse=False)
    return rows


RECHECK_DAYS = 90       # 보도가 없던 사건은 이 기간이 지나야 다시 검색한다


def pick(rows: list[tuple], items: dict, checked: dict, limit: int, today: str) -> list[tuple]:
    """이번에 검색할 사건. 한 번도 안 본 사건 → 확인한 지 오래된 사건 순서.
    (보도 없음을 기록하지 않아 매번 같은 120건만 검색하던 문제를 막는다)"""
    cutoff = (datetime.fromisoformat(today) - timedelta(days=RECHECK_DAYS)).date().isoformat()
    seen, todo = set(), []
    for r in rows:
        no = r[1]
        if no in items or no in seen or checked.get(no, "") > cutoff:
            continue
        seen.add(no)
        todo.append(r)
    todo.sort(key=lambda r: checked.get(r[1], ""))   # 안정 정렬 — 같은 조건에서는 형량 큰 순서 유지
    return todo[:limit]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=400)
    ap.add_argument("--min-years", type=float, default=3)
    ap.add_argument("--workers", type=int, default=1)
    ap.add_argument("--interval", type=float, default=3.5, help="요청 사이 간격(초). 3.5초 미만은 차단 위험")
    ap.add_argument("--deadline-minutes", type=float, default=20,
                    help="이 시간이 지나면 남은 사건을 접고 저장한다(호출한 쪽 상한 25분보다 짧게)")
    args = ap.parse_args()
    deadline = time.monotonic() + args.deadline_minutes * 60
    OUT.mkdir(parents=True, exist_ok=True)

    cache = load_json(CACHE_PATH, {"items": {}})
    items: dict = cache.get("items") or {}
    checked: dict = cache.get("checked") or {}      # 보도가 없던 사건번호 → 확인한 날짜
    today = datetime.now(KST).date().isoformat()
    todo = pick(candidates(args.limit, args.min_years), items, checked, args.limit, today)
    print(f"[news] 대상 {len(todo)}건 (보도 있음 {len(items)}건 · 보도 없음 확인 {len(checked)}건)")

    lock_holder = {"n": 0}

    def job(row: tuple) -> tuple[str, list[dict] | None]:
        ident, case_no, decided, years = row
        if time.monotonic() > deadline:
            return case_no, None
        hits = rss(f'"{case_no}"')
        if hits == []:
            hits = rss(f'"{case_no}" 판결')  # 사건번호만으로 안 걸릴 때 한 번 더
        if hits is None:
            time.sleep(max(3.5, args.interval))
            return case_no, None
        # 판결일 ±18개월 밖의 기사는 다른 사건일 수 있으니 버린다
        year = int((decided or "0")[:4] or 0)
        filtered = []
        for h in hits:
            if h["d"] and year:
                gy = int(h["d"][:4])
                if abs(gy - year) > 2:
                    continue
            filtered.append(h)
        time.sleep(max(3.5, args.interval))
        lock_holder["n"] += 1
        if lock_holder["n"] % 40 == 0:
            print(f"[news] {lock_holder['n']}/{len(todo)}", flush=True)
        return case_no, filtered[:4]

    def save_cache() -> None:
        CACHE_PATH.write_text(json.dumps(
            {"schema": "letslaw.analysis.news.v1",
             "updated_at": datetime.now(KST).isoformat(timespec="seconds"),
             "items": items, "checked": checked},
            ensure_ascii=False), encoding="utf-8")

    with ThreadPoolExecutor(max_workers=max(1, args.workers)) as pool:
        for i, (case_no, hits) in enumerate(pool.map(job, todo), 1):
            if hits:
                items[case_no] = hits
                checked.pop(case_no, None)
            elif hits is not None:   # 정상 응답인데 보도가 없음 — 기록해 두고 다음 사건으로 넘어간다
                checked[case_no] = today
            # None(차단·접속 오류·시간 초과)은 남기지 않는다 → 다음 실행에서 다시 본다
            if i % 50 == 0:          # 중간에 끊겨도 여기까지는 남는다
                save_cache()

    save_cache()

    # 판례 seq 기준으로 다시 묶는다(화면은 seq 로 찾는다)
    import case_store
    seq_of = {r.get("case_no"): seq for seq, r in case_store.load_all().items() if r.get("case_no")}
    out = {seq_of[no]: hits for no, hits in items.items() if no in seq_of and hits}
    (OUT / "news.json").write_text(json.dumps(
        {"schema": "letslaw.analysis.newsindex.v1",
         "updated_at": datetime.now(KST).isoformat(timespec="seconds"), "cases": len(out), "items": out},
        ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(json.dumps({"cached_cases": len(items), "with_news": len(out), "no_news": len(checked)}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
