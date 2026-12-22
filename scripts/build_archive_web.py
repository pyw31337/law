#!/usr/bin/env python3
"""
scripts/build_archive_web.py
SQLite 원장(statutes_master.db + lawgo_prec.db)에 쌓인 법제처 자료 전체를 화면이 바로 읽는 정적 JSON 으로 만든다.

만드는 것 (data/archive/)
  manifest.json          전체·유형별·분야별·연도별 실측 건수 (DB SELECT count 기준)
  t/<topic>.json         12개 상황별 목록(유형별 최근 N건 + 전체 건수)
  type/<t>/<year>.json   판례·헌재·법령해석·행정심판 연도별 전체 목록
  search/index.json      검색색인 목차(유형·연도 묶음별 건수)
  search/<t>-<year>.json 검색색인 묶음 [일련번호, 제목, 날짜] — 17.6만 건을 한 파일로 내려받지 않게 나눈다
  statutes.json          법령 목록(조문 수·시행일)
  law/<law_id>.json      법령 조문 전문
  judges.json            보도에 등장한 재판장 색인(법원별)

원칙: 화면에 보이는 건수는 모두 이 스크립트가 DB에서 센 값이다(허수 금지, RULE #75).
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sqlite3
import sys
import unicodedata
from datetime import datetime, timezone, timedelta
from html.parser import HTMLParser
from pathlib import Path

KST = timezone(timedelta(hours=9))
ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
OUT = DATA / "archive"

sys.path.insert(0, str(Path(__file__).resolve().parent))
import law_names
import law_taxonomy  # noqa: E402
import lawdb  # noqa: E402  판례는 data/lawgo_prec.db 에 있다(100MB 파일 제한)

DB = lawdb.MAIN_DB
TOPIC_CAP = 600           # 상황 페이지에 바로 보여줄 유형별 최근 건수(나머지는 전체 목록에서)
SNIP = 150
TYPE_ORDER = ("prec", "detc", "expc", "decc")
SHARD_DIR = OUT / "search"
TITLE_MAX = 120   # 검색 색인 제목 길이. 예전 64자 절단은 해석례 80%·판례 5%의 제목을 말없이 잘랐다.


def short_title(t: str | None) -> str:
    """색인용 제목. 너무 길면 자르되, 잘렸다는 걸 화면에서 알 수 있게 말줄임표를 붙인다."""
    t = " ".join((t or "").split())
    return t if len(t) <= TITLE_MAX else t[:TITLE_MAX - 1].rstrip() + "…"


def snip_of(text: str) -> str:
    s = re.sub(r"\s+", " ", (text or "")).strip()
    return s[:SNIP]


def year_of(date: str, fallback: str) -> str:
    """선고일자에서 연도를 뽑는다. 법제처 목록 API 가 날짜를 0001.01.01 로 주는 자료(약 2.9만 건)는
    '0000'(연도 미상) 묶음으로 모은다 — 0001년 자료처럼 보이지 않게."""
    m = re.match(r"(\d{4})", date or "")
    if m:
        return "0000" if m.group(1) == "0001" else m.group(1)
    return fallback


def load_topics() -> list[dict]:
    return json.loads((DATA / "topics.json").read_text(encoding="utf-8"))["topics"]


class _ArticleMetadataParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.values: dict[str, list[str]] = {}

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag.lower() != "meta":
            return
        meta = {key.lower(): value for key, value in attrs if value is not None}
        content = meta.get("content", "")
        for key in ("property", "name", "itemprop"):
            name = meta.get(key, "").lower()
            if name and content:
                self.values.setdefault(name, []).append(" ".join(content.split()))

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.handle_starttag(tag, attrs)


def _meta_content(page: str, *names: str) -> str:
    parser = _ArticleMetadataParser()
    parser.feed(page)
    for name in names:
        values = parser.values.get(name.lower()) or []
        if values:
            return values[0]
    return ''


def _is_article_title(title: str) -> bool:
    title = " ".join((title or "").split())
    if not title:
        return False
    lowered = title.casefold()
    placeholders = ("기사 제목 미확인", "제목 미확인", "제목 없음", "unknown", "untitled", "no title")
    if any(value in lowered for value in placeholders):
        return False
    if any(char == "\ufffd" or unicodedata.category(char) in {"Cc", "Cs", "Co"} for char in title):
        return False
    has_hangul = re.search(r"[\u1100-\u11ff\u3130-\u318f\uac00-\ud7a3]", title)
    if not has_hangul and any(ord(char) > 127 and char.isalpha() for char in title):
        return False
    return True


def _title_needs_refresh(title: str) -> bool:
    title = " ".join((title or "").split())
    if not _is_article_title(title):
        return True
    return (len(title) < 20 or title.endswith((",", "，", ":", "：", ";"))
            or bool(re.fullmatch(r"\[[^\]]{1,24}\]", title)))


def _decode_article_page(raw: bytes, header_charset: str) -> str:
    declared = re.search(rb'<meta[^>]+charset\s*=\s*["\']?\s*([-\w]+)', raw[:4096], re.I)
    charset = declared.group(1).decode('ascii', 'ignore') if declared else header_charset
    return raw.decode(charset or 'utf-8', 'replace')


def fetch_article_meta(url: str, attempts: int = 3) -> list:
    """기사 제목·언론사·날짜를 원문 페이지에서 읽는다. 일시 오류(시간 초과·429·5xx)는 늘려 가며 재시도한다."""
    import html as html_mod
    import time
    import urllib.error
    import urllib.request
    page = None
    for i in range(attempts):
        try:
            req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0'})
            with urllib.request.urlopen(req, timeout=8 + 6 * i) as resp:
                raw = resp.read(262144)
                page = _decode_article_page(raw, resp.headers.get_content_charset() or 'utf-8')
            break
        except urllib.error.HTTPError as exc:
            if exc.code in (400, 401, 403, 404, 410):   # 다시 해도 같은 결과 — 접근 불가 기사
                break
            time.sleep(1 + i)
        except Exception:
            time.sleep(1 + i)
    if page is None:
        return [url, '', '', '']
    title = _meta_content(page, 'og:title', 'twitter:title', 'title', 'headline')
    if not title:
        m = re.search(r'<title[^>]*>([^<]+)</title>', page, re.I)
        title = ' '.join(html_mod.unescape(m.group(1)).split()) if m else ''
    if not _is_article_title(title):
        title = ''
    press = _meta_content(page, 'og:site_name', 'article:publisher')
    date = _meta_content(page, 'article:published_time', 'og:published_time', 'datePublished')[:10]
    if not re.fullmatch(r'20\d{2}-\d{2}-\d{2}', date or ''):
        m = re.search(r'(20\d{2})[/_-]?(0[1-9]|1[0-2])[/_-]?([0-3]\d)', url)
        date = '-'.join(m.groups()) if m else ''
    return [url, title, press, date]


def judge_article(case, cache: dict) -> list:
    if isinstance(case, dict):
        row = [case.get('url') or case.get('u') or '', case.get('title') or case.get('t') or '', case.get('press') or case.get('p') or '', (case.get('date') or case.get('d') or '')[:10]]
    elif isinstance(case, (list, tuple)):
        row = (list(case) + ['', '', '', ''])[:4]
    else:
        row = [str(case), '', '', '']
    if _title_needs_refresh(row[1]):
        row[1] = ''
    cached = cache.get(row[0]) or []
    cached_title = cached[1] if len(cached) > 1 and _is_article_title(cached[1]) else ''
    return [row[0], row[1] or cached_title, row[2] or (cached[2] if len(cached) > 2 else ''), row[3] or (cached[3] if len(cached) > 3 else '')]


def build_judges() -> None:
    # ---- 재판장 색인(보도 기반) -----------------------------------------
    judges_path = OUT / "judges.json"
    src = DATA / "judges_from_news.json"
    if not src.exists():
        try:
            import urllib.request
            url = "https://raw.githubusercontent.com/pyw31337/law/legal/legal/v1/people/judges_from_news.json"
            with urllib.request.urlopen(url, timeout=30) as resp:
                src.write_bytes(resp.read())
        except Exception as exc:  # noqa: BLE001
            print(f"[warn] judges index: {exc}")
    if src.exists():
        raw = json.loads(src.read_text(encoding="utf-8"))
        cache = {}
        if judges_path.exists():
            try:
                for old in json.loads(judges_path.read_text(encoding="utf-8")):
                    for a in old[3] or []:
                        if (isinstance(a, list) and a and a[0] and len(a) > 1
                                and _is_article_title(a[1]) and not _title_needs_refresh(a[1])):
                            cache[a[0]] = a
            except Exception:
                cache = {}
        missing = sorted({judge_article(c, cache)[0] for v in raw.values() if v.get("name") for c in (v.get("cases") or [])[:6] if _title_needs_refresh(judge_article(c, cache)[1])})
        if missing:
            from concurrent.futures import ThreadPoolExecutor
            with ThreadPoolExecutor(max_workers=8) as pool:
                for row in pool.map(fetch_article_meta, missing):
                    if _is_article_title(row[1]):
                        cache[row[0]] = row
        judges = [[v["name"], v.get("court", ""), len(v.get("cases") or []), [judge_article(c, cache) for c in (v.get("cases") or [])[:6]]] for v in raw.values() if v.get("name")]
        # 보도 건수로 줄 세우면 순위처럼 보인다 — 법원 이름순으로만 정렬한다
        judges.sort(key=lambda x: (x[1] or "", x[0]))
        judges_path.write_text(json.dumps(judges, ensure_ascii=False, separators=(",", ":")) + "\n",
                               encoding="utf-8")


def _read_json(path: Path, default):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return default


def extended_statutes(db_ids: set[str]) -> tuple[list[dict], dict]:
    """legal 브랜치가 보관하는 핵심 법령(scripts/legal/statutes.py)을 화면 형식으로 읽는다.

    원장을 읽지 못한 법령은 이미 공개한 화면 파일을 그대로 유지한다(RULE #79 직전 결과 유지).
    """
    root = os.environ.get("LETSLAW_LEGAL_ROOT", "")
    src = Path(root) / "statutes" if root else None
    index = _read_json(src / "index.json", {}) if src else {}
    core = {law_names.key(n) for n in law_names.CORE}
    laws = {}
    for row in _read_json(OUT / "statutes.json", []):
        if row[0] not in db_ids:
            kept = _read_json(OUT / "law" / f"{row[0]}.json", None)
            if kept:
                laws[row[0]] = kept
    for path in sorted(src.glob("[0-9]*.json")) if src and src.is_dir() else []:
        d = _read_json(path, None)
        if not d or not d.get("articles") or d["id"] in db_ids:
            continue
        if law_names.key(d["name"]) not in core and d["id"] not in laws:
            continue                       # 나머지 법령은 배포할 때 합친다(scripts/publish_statutes.py)
        laws[d["id"]] = {"id": d["id"], "name": d["name"], "enforced": d["enforced"], "ministry": d["ministry"],
                         "type": d["type"], "count": len(d["articles"]), "articles": d["articles"]}
        soon = (index.get("upcoming") or {}).get(d["id"]) or []
        if soon:
            laws[d["id"]]["upcoming"] = [u["enforced"] for u in soon]
    return list(laws.values()), index


def write_statute_observability(index: dict, stored: int) -> None:
    """법령 수집 실측(RULE #75). 원장 색인을 읽지 못하면 직전 값을 둔다."""
    path = DATA / "observability" / "statutes.json"
    out = _read_json(path, {})
    out["schema"] = "letslaw.observability.statutes.v1"
    out["published_laws"] = stored
    if index.get("official"):
        laws = index.get("laws") or {}
        run = index.get("last_run") or {}
        out["official"] = index["official"]
        out["archive"] = {"stored": sum(1 for h in laws.values() if h.get("mst")), "target": len(laws),
                          "pending": run.get("pending"), "missing": index.get("missing") or [],
                          "gone": index.get("gone") or [],
                          "problems": {h.get("name") or i: h["problem"] for i, h in laws.items() if h.get("problem")},
                          "updated": index.get("updated")}
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(out, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--cap", type=int, default=TOPIC_CAP)
    args = ap.parse_args()

    now = datetime.now(KST).isoformat(timespec="seconds")
    topics = load_topics()
    for name in ("t", "type", "law"):
        (OUT / name).mkdir(parents=True, exist_ok=True)

    with sqlite3.connect(DB) as conn:
        conn.row_factory = sqlite3.Row
        rows = conn.execute(lawdb.all_rows_sql(conn)).fetchall()   # 본체 + precdb(있으면)
        statutes = conn.execute(
            "SELECT law_id, law_name, total_articles, enforced_at, ministry, law_type FROM statutes ORDER BY law_name"
        ).fetchall()
        bills = conn.execute(
            "SELECT bill_no, bill_name, committee, proposer, propose_dt, proc_result, domain, detail_link"
            " FROM korean_bills_live ORDER BY propose_dt DESC"
        ).fetchall()
        article_total = conn.execute("SELECT count(*) FROM articles").fetchone()[0]

    # ---- 유형·연도별 목록 -------------------------------------------------
    by_type: dict[str, list] = {t: [] for t in TYPE_ORDER}
    by_type["bill"] = []
    year_index: dict[str, dict[str, list]] = {t: {} for t in TYPE_ORDER}
    year_counts: dict[str, dict[str, int]] = {t: {} for t in TYPE_ORDER}

    for row in rows:
        kind = row["kind"]
        if kind not in by_type:
            continue
        seq = row["id"].split(":", 1)[1]
        date = (row["decided"] or "").strip()
        rec = [seq, row["title"] or row["case_no"] or "", row["case_no"] or "", date,
               row["court"] or "", law_taxonomy.by_title(row["title"]) or row["cat"] or "", snip_of(row["summary"])]
        by_type[kind].append(rec)
        year = year_of(date, "0000")
        year_index[kind].setdefault(year, []).append(rec)
        year_counts[kind][year] = year_counts[kind].get(year, 0) + 1

    # 분야별 건수는 법제처 자료 전체(판례·헌재·해석·행정심판) 기준으로 센다
    all_cat: dict[str, int] = {}
    for kind in TYPE_ORDER:
        for rec in by_type[kind]:
            key = rec[5] or "기타"
            all_cat[key] = all_cat.get(key, 0) + 1

    bill_recs = []
    for b in bills:
        bill_recs.append([b["bill_no"] or "", b["bill_name"] or "", b["proposer"] or "", b["propose_dt"] or "",
                          b["committee"] or "", b["domain"] or "", (b["proc_result"] or ""), b["detail_link"] or ""])

    for kind in TYPE_ORDER:
        folder = OUT / "type" / kind
        folder.mkdir(parents=True, exist_ok=True)
        for year, recs in year_index[kind].items():
            recs.sort(key=lambda r: (r[3] or ""), reverse=True)
            (folder / f"{year}.json").write_text(
                json.dumps(recs, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")
        for old in folder.glob("*.json"):
            if old.stem not in year_index[kind]:
                old.unlink()

    # ---- 상황(토픽)별 -----------------------------------------------------
    topic_manifest = []
    for topic in topics:
        kws = [k for k in (topic.get("keywords") or []) if k]
        strong = [k for k in kws if len(k) >= 4]   # 그 상황에만 쓰이는 긴 단어(전세사기·계약사기 등)
        cat = topic.get("cat", "")
        counts = {t: 0 for t in TYPE_ORDER}
        counts["bill"] = 0
        loose = {t: 0 for t in TYPE_ORDER}
        loose["bill"] = 0
        picked: dict[str, list] = {t: [] for t in TYPE_ORDER}
        picked["bill"] = []

        def collect(kind: str, rec, hay: str, date: str, item_cat: str):
            hits = sum(1 for k in kws if k in hay)
            if not hits:
                return
            loose[kind] += 1
            # 관련 판정: 단어가 2개 이상 겹치거나, 같은 법률 분야이거나, 그 상황에만 쓰는 긴 단어가 들어 있을 때
            if hits >= 2 or (item_cat and item_cat == cat) or any(k in hay for k in strong):
                counts[kind] += 1
                picked[kind].append((hits, str(date or ""), rec))

        for kind in TYPE_ORDER:
            for rec in by_type[kind]:
                collect(kind, rec, (rec[1] or "") + " " + (rec[6] or ""), rec[3], rec[5])
        for rec in bill_recs:   # 의안은 이름만 본다(소관위원회 이름이 섞이면 '교통' 같은 단어가 과대 집계된다)
            collect("bill", rec, (rec[1] or ""), rec[3], rec[5])
        for kind in picked:
            rows_k = picked[kind]
            rows_k.sort(key=lambda x: x[1], reverse=True)     # 최신순
            rows_k.sort(key=lambda x: x[0], reverse=True)     # 겹친 단어가 많은 순(안정 정렬)
            picked[kind] = [rec for _, _, rec in rows_k[:args.cap]]
        total = sum(counts.values())
        payload = {   # generated_at 은 넣지 않는다 — 내용이 같으면 파일도 같아야 git 이 매일 같은 blob 을 쌓지 않는다
            "id": topic["id"], "name": topic["name"], "q": topic.get("q", ""), "cat": cat,
            "counts": counts, "loose_counts": loose, "total": total, "cap": args.cap,
            "items": picked,
        }
        (OUT / "t" / f"{topic['id']}.json").write_text(
            json.dumps(payload, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")
        topic_manifest.append({"id": topic["id"], "name": topic["name"], "cat": cat,
                               "counts": counts, "loose": loose, "total": total})

    # ---- 검색 색인(유형·연도 묶음) ---------------------------------------
    # 17.6만 건을 한 파일(search.json)로 내려받으면 모바일에서 수십 MB 를 파싱해야 한다.
    # 묶음을 최신 연도부터 두고, 화면은 검색어가 들어올 때 필요한 묶음만 차례로 읽는다.
    SHARD_DIR.mkdir(parents=True, exist_ok=True)
    shards: list[dict] = []
    written: set[str] = set()
    for kind in TYPE_ORDER:
        buckets: dict[str, list] = {}
        for rec in by_type[kind]:
            buckets.setdefault(year_of(rec[3], "0000"), []).append([rec[0], short_title(rec[1]), rec[3] or ""])
        for year in sorted(buckets, reverse=True):
            items = sorted(buckets[year], key=lambda r: r[2] or "", reverse=True)
            name = f"{kind}-{year}.json"
            (SHARD_DIR / name).write_text(
                json.dumps(items, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")
            written.add(name)
            shards.append({"t": kind, "y": year, "f": name, "n": len(items)})
    bill_items = sorted(([r[0], short_title(r[1]), r[3] or ""] for r in bill_recs),
                        key=lambda r: r[2] or "", reverse=True)
    (SHARD_DIR / "bill-all.json").write_text(
        json.dumps(bill_items, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")
    written.add("bill-all.json")
    shards.append({"t": "bill", "y": "all", "f": "bill-all.json", "n": len(bill_items)})
    for old in SHARD_DIR.glob("*.json"):            # 이번에 다시 만들지 않은 옛 묶음은 지운다
        if old.name not in written and old.name != "index.json":
            old.unlink()
    search_total = sum(s["n"] for s in shards)
    (SHARD_DIR / "index.json").write_text(json.dumps({
        "schema": "letslaw.search.v2", "total": search_total, "shards": shards,
    }, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")
    legacy = OUT / "search.json"                    # 예전 단일 색인은 남기지 않는다(같은 내용 25MB 중복)
    if legacy.exists():
        legacy.unlink()

    # ---- 법령 ------------------------------------------------------------
    with sqlite3.connect(DB) as conn:
        conn.row_factory = sqlite3.Row
        for law in statutes:
            arts = conn.execute(
                "SELECT art_no, art_sub, art_title, content FROM articles WHERE law_id=? ORDER BY art_no, art_sub",
                (law["law_id"],)).fetchall()
            payload = {
                "id": law["law_id"], "name": law["law_name"], "enforced": law["enforced_at"] or "",
                "ministry": law["ministry"] or "", "type": law["law_type"] or "",
                "count": len(arts),
                "articles": [[a["art_sub"] or f"제{a['art_no']}조", a["art_title"] or "", a["content"]] for a in arts],
            }
            (OUT / "law" / f"{law['law_id']}.json").write_text(
                json.dumps(payload, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")
    extra, legal_index = extended_statutes({s["law_id"] for s in statutes})
    for payload in extra:
        (OUT / "law" / f"{payload['id']}.json").write_text(
            json.dumps(payload, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")
    # [법령ID, 이름, 조문 수, 시행일, 소관부처, 종류, 분야]
    statute_index = [[s["law_id"], s["law_name"], s["total_articles"] or 0, s["enforced_at"] or "",
                      s["ministry"] or "", s["law_type"] or ""] for s in statutes]
    statute_index += [[p["id"], p["name"], p["count"], p["enforced"], p["ministry"], p["type"]] for p in extra]
    statute_index = [r + [law_names.CATEGORY.get(law_names.key(r[1]), "")]
                     for r in sorted(statute_index, key=lambda r: r[1])]
    write_statute_observability(legal_index, len(statute_index))
    (OUT / "statutes.json").write_text(
        json.dumps(statute_index, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")

    build_judges()

    # ---- 매니페스트 -------------------------------------------------------
    totals = {t: len(by_type[t]) for t in TYPE_ORDER}
    totals["bill"] = len(bill_recs)
    totals["statutes"] = len(statute_index)
    totals["articles"] = article_total + sum(p["count"] for p in extra)
    manifest = {
        "generated_at": now,
        "totals": totals,
        "sum_lawgo": sum(len(by_type[t]) for t in TYPE_ORDER),
        "years": year_counts,
        "categories": dict(sorted(all_cat.items(), key=lambda x: -x[1])),
        "topics": topic_manifest,
        "cap": args.cap,
        "search": {"total": search_total, "shards": len(shards), "index": "data/archive/search/index.json"},
        "sources": {
            "prec": "법제처 국가법령정보센터 판례", "detc": "헌법재판소 결정례",
            "expc": "법제처 법령해석례", "decc": "행정심판 재결례",
            "bill": "열린국회정보 22대 국회 의안", "statutes": "법제처 현행 법령 조문",
        },
    }
    (OUT / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(json.dumps({"totals": totals, "topics": [(t["id"], t["total"]) for t in topic_manifest][:12]},
                     ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
