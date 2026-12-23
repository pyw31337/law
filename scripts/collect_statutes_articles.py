#!/usr/bin/env python3
"""
scripts/collect_statutes_articles.py
국가법령정보센터 OPEN API 로 주요 생활법령의 **현행 조문 전문**을 받아 SQLite(statutes/articles)에 적재한다.

- 지금까지 statutes_master.db 의 조문은 손으로 적은 시드 57개뿐이었다(16개 법).
- 이 스크립트는 법령별 조문단위(항·호 포함)를 그대로 받아와 화면에서 조문 본문을 바로 펼칠 수 있게 한다.
- 시행일자(법령일련번호)가 바뀐 법령만 다시 받는다. 상태는 data/collect_state.json 의 statutes 에 남는다.
- 매일 실행해도 실제로 개정된 법령만 요청한다(부하·약관 준수).
"""
from __future__ import annotations

import argparse
import html
import json
import os
import re
import sqlite3
import sys
import time
import unicodedata
from datetime import datetime, timezone, timedelta
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import quote
from urllib.request import Request, urlopen

KST = timezone(timedelta(hours=9))
ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
DB = DATA / "statutes_master.db"
STATE_PATH = DATA / "collect_state.json"
OC = os.environ.get("LETSLAW_OC", "pyw31337")
HEADERS = {
    "User-Agent": "Mozilla/5.0 (LetsLaw legal archive; +https://pyw31337.github.io/law/)",
    "Referer": "https://pyw31337.github.io/",
    "Origin": "https://pyw31337.github.io",
}

# 렛츠로 상황·용어가 인용하는 법령 + 생활법률 기본법. (공식 법령명 그대로)
LAWS = [
    "대한민국헌법", "민법", "형법", "민사소송법", "민사집행법", "형사소송법",
    "주택임대차보호법", "상가건물 임대차보호법", "전세사기피해자 지원 및 주거안정에 관한 특별법",
    "공인중개사법", "부동산등기법", "주민등록법", "공동주택관리법", "소음ㆍ진동관리법",
    "근로기준법", "근로자퇴직급여 보장법", "최저임금법", "임금채권보장법", "산업안전보건법",
    "산업재해보상보험법", "중대재해 처벌 등에 관한 법률", "노동조합 및 노동관계조정법",
    "남녀고용평등과 일·가정 양립 지원에 관한 법률",
    "개인정보 보호법", "정보통신망 이용촉진 및 정보보호 등에 관한 법률",
    "전기통신금융사기 피해 방지 및 피해자산 환급에 관한 특별법",
    "보험업법", "상법", "약관의 규제에 관한 법률", "금융소비자 보호에 관한 법률",
    "자동차손해배상 보장법", "도로교통법", "교통사고처리 특례법",
    "가사소송법", "국민기초생활 보장법", "국민건강보험법", "국민연금법", "아동수당법",
    "영유아보육법", "아동복지법", "장애인복지법", "노인장기요양보험법",
    "행정심판법", "행정소송법", "국가배상법", "행정절차법", "행정기본법",
    "저작권법", "부정경쟁방지 및 영업비밀보호에 관한 법률",
    "특정경제범죄 가중처벌 등에 관한 법률", "부정청탁 및 금품등 수수의 금지에 관한 법률",
    "스토킹범죄의 처벌 등에 관한 법률", "성폭력범죄의 처벌 등에 관한 특례법",
    "가정폭력범죄의 처벌 등에 관한 특례법", "소송촉진 등에 관한 특례법",
    "질서위반행위규제법", "헌법재판소법", "공직선거법", "자본시장과 금융투자업에 관한 법률",
]


def norm(name: str) -> str:
    """법령명 비교용 정규화: 가운뎃점·공백·괄호 표기 흔들림을 흡수."""
    s = unicodedata.normalize("NFKC", name or "")
    s = s.replace("ㆍ", "·").replace("ᆞ", "·").replace("⋅", "·")
    return re.sub(r"\s+", "", s)


def clean(value, limit: int | None = None) -> str:
    if not value:
        return ""
    s = html.unescape(str(value))
    s = s.replace("<br/>", "\n").replace("<br>", "\n")
    s = re.sub(r"<[^>]+>", "", s)
    s = re.sub(r"[ \t\u00a0]+", " ", s)
    s = re.sub(r"\n{3,}", "\n\n", s).strip()
    return s[:limit] if limit else s


# law.go.kr 가 느린 날에는 법령 58종 전체 검색 × 재시도가 실행을 6시간
# 한도까지 끌고 간다(2026-12-12 daily_ingest #30). 호출당 상한을 줄이고
# 연속 실패 서킷 브레이커와 전체 마감 시각을 둔다.
DEADLINE = None
FAIL_STREAK = 0
FAIL_LIMIT = 4


def fetch_json(url: str, timeout: int = 20, attempt: int = 2):
    global FAIL_STREAK
    if FAIL_STREAK >= FAIL_LIMIT:
        return None
    if DEADLINE is not None and time.monotonic() > DEADLINE:
        return None
    last = None
    for k in range(attempt):
        try:
            with urlopen(Request(url, headers=HEADERS), timeout=timeout) as resp:
                FAIL_STREAK = 0
                return json.loads(resp.read().decode("utf-8", "replace"))
        except (HTTPError, URLError, TimeoutError, json.JSONDecodeError) as exc:
            last = exc
            if k + 1 < attempt:
                time.sleep(2)
    FAIL_STREAK += 1
    print(f"[warn] {type(last).__name__}: {last} (연속 실패 {FAIL_STREAK}/{FAIL_LIMIT})", file=sys.stderr)
    return None


def load_state() -> dict:
    if STATE_PATH.exists():
        try:
            return json.loads(STATE_PATH.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            return {}
    return {}


def save_state(state: dict) -> None:
    tmp = STATE_PATH.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(state, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    tmp.replace(STATE_PATH)


def ensure_schema(conn: sqlite3.Connection) -> None:
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS statutes (
            law_id TEXT PRIMARY KEY, law_name TEXT NOT NULL, category TEXT NOT NULL,
            promulgation_date TEXT, total_articles INTEGER, updated_at TEXT);
        CREATE TABLE IF NOT EXISTS articles (
            id TEXT PRIMARY KEY, law_id TEXT NOT NULL, law_name TEXT NOT NULL,
            art_no INTEGER NOT NULL, art_title TEXT, content TEXT NOT NULL, updated_at TEXT);
        CREATE INDEX IF NOT EXISTS articles_law ON articles(law_id, art_no);
    """)
    cols = {r[1] for r in conn.execute("PRAGMA table_info(statutes)")}
    for name, ddl in (("mst", "TEXT"), ("enforced_at", "TEXT"), ("ministry", "TEXT"), ("law_type", "TEXT")):
        if name not in cols:
            conn.execute(f"ALTER TABLE statutes ADD COLUMN {name} {ddl}")
    cols = {r[1] for r in conn.execute("PRAGMA table_info(articles)")}
    for name, ddl in (("art_sub", "TEXT"), ("body", "TEXT")):
        if name not in cols:
            conn.execute(f"ALTER TABLE articles ADD COLUMN {name} {ddl}")
    conn.commit()


def search_rows(query: str, pages: int = 2) -> list:
    out = []
    for page in range(1, pages + 1):
        payload = fetch_json(
            "https://www.law.go.kr/DRF/lawSearch.do?OC=" + quote(OC) +
            f"&target=law&type=JSON&display=100&page={page}&query=" + quote(query))
        if not payload:
            break
        body = payload.get("LawSearch") or {}
        rows = body.get("law") or []
        if isinstance(rows, dict):
            rows = [rows]
        out.extend(rows)
        total = int(str(body.get("totalCnt") or 0) or 0)
        if not rows or page * 100 >= total:
            break
    return out


def find_law(name: str) -> dict | None:
    """정확한 법령명으로 찾는다. 이름 표기가 달라 실패하면 앞부분만으로 다시 찾는다."""
    target = norm(name)
    queries = [name]
    words = name.split()
    if len(words) > 1:
        queries.append(words[0])
    if len(name) > 6:
        queries.append(name[:6])
    seen = set()
    for query in queries:
        if query in seen:
            continue
        seen.add(query)
        rows = search_rows(query)
        exact = [r for r in rows if norm(r.get("법령명한글", "")) == target]
        if not exact:
            exact = [r for r in rows if norm(r.get("법령명한글", "")).replace("특별법", "특례법") == target.replace("특별법", "특례법")]
        if exact:
            exact.sort(key=lambda r: (r.get("법령구분명") != "법률", r.get("현행연혁코드") != "현행"))
            return exact[0]
    return None


def _flat(value) -> list[str]:
    """법제처 응답의 목내용은 문자열이거나 (중첩) 문자열 목록이다."""
    if isinstance(value, list):
        return [t for v in value for t in _flat(v)]
    return [str(value)] if value else []


def compose_article(unit: dict) -> tuple[str, str]:
    """조문단위 → (조문제목, 본문). 항·호를 순서대로 붙인다."""
    title = clean(unit.get("조문제목") or "")
    head = clean(unit.get("조문내용") or "")
    lines = []
    hangers = unit.get("항") or []
    if isinstance(hangers, (str, dict)):
        hangers = [hangers]
    for hang in hangers:
        if isinstance(hang, str):
            lines.append(clean(hang))
            continue
        content = clean(hang.get("항내용") or "")
        subs = hang.get("호") or []
        if isinstance(subs, (str, dict)):
            subs = [subs]
        lines.append(content)
        for ho in subs:
            if isinstance(ho, str):
                lines.append(clean(ho))
                continue
            lines.append(clean(ho.get("호내용") or ""))
            moks = ho.get("목") or []
            if isinstance(moks, (str, dict)):
                moks = [moks]
            for mok in moks:   # 가·나·다목. 빠뜨리면 '다음 각 목의 어느 하나'에서 조문이 끊긴다
                text = mok if isinstance(mok, str) else mok.get("목내용")
                lines.extend(clean(t) for t in _flat(text))
    body = "\n".join(x for x in lines if x)
    if not body:
        body = head
    text = f"{head}\n{body}".strip() if head and body and head not in body else (head or body)
    if not title:
        m = re.match(r"제\s*\d+조(?:의\d+)?\s*\(([^)]+)\)", head)
        title = m.group(1).strip() if m else ""
    return title, text


def ingest_law(conn: sqlite3.Connection, name: str, info: dict) -> dict:
    mst = str(info.get("법령일련번호") or "")
    enforced = str(info.get("시행일자") or "")
    # target=law 는 여러 날로 나눠 시행되는 개정에서 아직 시행 전인 조문을 돌려준다. 시행일을 지정해 받는다.
    detail = fetch_json(f"https://www.law.go.kr/DRF/lawService.do?OC={quote(OC)}&target=eflaw&MST={mst}&efYd={enforced}&type=JSON")
    if not detail:
        return {"law": name, "status": "fetch_failed"}
    law = detail.get("법령") or {}
    basic = law.get("기본정보") or {}
    if str(basic.get("시행일자") or "") != enforced:
        return {"law": name, "status": "enforced_mismatch", "want": enforced, "got": basic.get("시행일자")}
    ministry = basic.get("소관부처") or {}
    if isinstance(ministry, dict):
        ministry = ministry.get("content") or ""
    law_id = str(basic.get("법령ID") or info.get("법령ID") or norm(name))
    units = ((law.get("조문") or {}).get("조문단위")) or []
    if isinstance(units, dict):
        units = [units]
    articles = []
    for unit in units:
        if unit.get("조문여부") != "조문":
            continue
        no = str(unit.get("조문번호") or "").strip()
        if not no.isdigit():
            continue
        sub = str(unit.get("조문가지번호") or "").strip()
        title, text = compose_article(unit)
        if not text:
            continue
        articles.append((f"제{no}조" + (f"의{sub}" if sub else ""), title, text))
    return store_law(conn, name, {
        "id": law_id, "name": clean(info.get("법령명한글") or name), "mst": mst, "enforced": enforced,
        "promulgated": str(info.get("공포일자") or ""), "ministry": clean(ministry, 60),
        "type": str(info.get("법령구분명") or ""), "articles": articles})


def store_law(conn: sqlite3.Connection, name: str, law: dict) -> dict:
    """법령 하나의 조문을 통째로 바꿔 넣는다. law 는 legal 브랜치 statutes/<법령ID>.json 과 같은 모양."""
    now = datetime.now(KST).isoformat(timespec="seconds")
    law_id, law_name = law["id"], law["name"]
    rows = []
    for label, title, text in law["articles"]:
        m = re.fullmatch(r"제(\d+)조(?:의(\d+))?", label)
        if m and text:
            rows.append((f"{law_id}:{label}", law_id, law_name, int(m[1]), title, text, now, label, m[2] or ""))
    if not rows:
        return {"law": name, "status": "no_articles"}
    # 예전 손으로 적은 시드(law_id='civil' 등)와 같은 법령이면 중복되므로 이름 기준으로 먼저 지운다
    old = [r[0] for r in conn.execute("SELECT law_id FROM statutes WHERE law_name=? AND law_id<>?", (law_name, law_id))]
    for oid in old:
        conn.execute("DELETE FROM articles WHERE law_id=?", (oid,))
        conn.execute("DELETE FROM statutes WHERE law_id=?", (oid,))
    conn.execute("DELETE FROM articles WHERE law_id=? OR law_name=?", (law_id, law_name))
    conn.execute(
        "INSERT INTO statutes (law_id, law_name, category, promulgation_date, total_articles, updated_at, mst, enforced_at, ministry, law_type)"
        " VALUES (?,?,?,?,?,?,?,?,?,?)"
        " ON CONFLICT(law_id) DO UPDATE SET law_name=excluded.law_name, total_articles=excluded.total_articles,"
        " updated_at=excluded.updated_at, mst=excluded.mst, enforced_at=excluded.enforced_at,"
        " ministry=excluded.ministry, law_type=excluded.law_type",
        (law_id, law_name, "생활법령", law["promulgated"], len(rows), now, law["mst"], law["enforced"],
         law["ministry"], law["type"]),
    )
    conn.executemany(
        "INSERT OR REPLACE INTO articles (id, law_id, law_name, art_no, art_title, content, updated_at, art_sub, body)"
        " VALUES (?,?,?,?,?,?,?,?,?)", rows)
    conn.commit()
    return {"law": name, "status": "ok", "law_id": law_id, "mst": law["mst"],
            "articles": len(rows), "enforced": law["enforced"]}


def archived_laws(root: str) -> dict[str, Path]:
    """legal 브랜치가 보관하는 현행 조문(scripts/legal/statutes.py). {정규화한 법령명: 파일}.

    러너가 법제처에 접속하지 못하는 날에도 조문을 맞추려고 API 보다 먼저 쓴다(RULE #79).
    시행일이 바뀌었는데 아직 새 본문을 못 받은 법령(want 가 다른 법령)은 빼서 API 로 확인하게 한다.
    """
    if not root:
        return {}
    base = Path(root) / "statutes"
    try:
        laws = json.loads((base / "index.json").read_text(encoding="utf-8"))["laws"]
    except (OSError, KeyError, json.JSONDecodeError):
        return {}
    out = {}
    for law_id, h in laws.items():
        want = h.get("want") or h
        if h.get("mst") and h.get("fmt") == FORMAT and (want.get("mst"), want.get("enforced")) == (h["mst"], h["enforced"]):
            out[norm(h["name"])] = base / f"{law_id}.json"
    return out


def from_archive(conn: sqlite3.Connection, name: str, path: Path, book: dict, force: bool = False) -> dict | None:
    """보관본으로 갱신한다. 보관본을 읽지 못하거나 저장된 것보다 오래됐으면 None(API 로 확인)."""
    try:
        law = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    key = norm(law["name"])
    prev = book.get(key) or {}
    if (prev.get("enforced") or "") > law["enforced"]:
        return None
    stamp = datetime.now(KST).isoformat(timespec="seconds")
    have = conn.execute("SELECT count(*) FROM articles WHERE law_id=?", (law["id"],)).fetchone()[0]
    if have and not force and (prev.get("mst"), prev.get("enforced"), prev.get("fmt")) == (law["mst"], law["enforced"], FORMAT):
        res = {"law": name, "status": "unchanged", "articles": have}
        prev["checked_at"] = stamp
    else:
        res = store_law(conn, name, law)
        if res["status"] != "ok":
            return None
        book[key] = {"mst": res["mst"], "enforced": res["enforced"], "articles": res["articles"], "fmt": FORMAT,
                     "at": stamp, "checked_at": stamp}
    book.setdefault(norm(name), {})["checked_at"] = stamp
    return {**res, "source": "legal"}


# 조문 조립 방식의 판. 바꾸면 시행일이 같아도 한 번 다시 받는다(2: 목 포함·시행일 기준 본문).
FORMAT = 2


def by_oldest_check(names: list[str], book: dict) -> list[str]:
    """확인한 지 가장 오래된 법령부터. 59종 ÷ 예산 20이면 3일에 전체를 한 번 확인한다.
    (시작 위치를 날짜로 하루 한 칸씩 돌리던 방식은 최대 39일 동안 확인하지 않는 법령을 만들었다)"""
    def last(name: str) -> str:
        entry = book.get(norm(name)) or {}
        return entry.get("checked_at") or entry.get("at") or ""
    return sorted(names, key=last)


def rebuild_fts(conn: sqlite3.Connection) -> None:
    try:
        conn.executescript("""
            CREATE VIRTUAL TABLE IF NOT EXISTS articles_fts USING fts5(
                law_name, art_title, content, content='articles', content_rowid='rowid');
        """)
        conn.execute("INSERT INTO articles_fts(articles_fts) VALUES('rebuild')")
        conn.commit()
    except sqlite3.OperationalError:
        pass


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--force", action="store_true", help="시행일자가 같아도 다시 받는다")
    ap.add_argument("--limit", type=int, default=0, help="이번 실행에서 처리할 법령 수 제한(0=전체)")
    ap.add_argument("--only", default="", help="쉼표로 지정한 법령명만")
    ap.add_argument("--search-budget", type=int, default=20,
                    help="이번 실행에서 법령 검색(find_law)할 최대 법령 수. 나머지는 다음 실행으로 미룬다")
    ap.add_argument("--deadline-minutes", type=float, default=20,
                    help="이 시간이 지나면 남은 법령을 접고 종료한다")
    args = ap.parse_args()
    global DEADLINE
    DEADLINE = time.monotonic() + args.deadline_minutes * 60

    names = [n.strip() for n in args.only.split(",") if n.strip()] or LAWS
    state = load_state()
    book = state.setdefault("statutes", {})
    if not args.only and len(names) > 1:
        names = by_oldest_check(names, book)
    results = []
    archive = archived_laws(os.environ.get("LETSLAW_LEGAL_ROOT", ""))
    with sqlite3.connect(DB) as conn:
        ensure_schema(conn)
        done = 0
        searched = 0
        for name in names:
            res = from_archive(conn, name, archive[norm(name)], book, args.force) if norm(name) in archive else None
            if res:
                results.append(res)
                continue
            if args.limit and done >= args.limit:
                break
            if searched >= args.search_budget:
                results.append({"law": name, "status": "deferred_budget"})
                continue
            if DEADLINE is not None and time.monotonic() > DEADLINE:
                results.append({"law": name, "status": "deferred_deadline"})
                continue
            searched += 1
            info = find_law(name)
            if info or FAIL_STREAK == 0:
                # 공식 표기가 LAWS 의 이름과 달라도(특례법/특별법) 확인 순서가 돌아가게 LAWS 이름으로도 남긴다.
                # 호출 실패는 확인한 것이 아니므로 남기지 않는다.
                book.setdefault(norm(name), {})["checked_at"] = datetime.now(KST).isoformat(timespec="seconds")
            if not info:
                results.append({"law": name, "status": "not_found" if FAIL_STREAK == 0 else "fetch_failed"})
                continue
            key = norm(info.get("법령명한글") or name)
            prev = book.get(key) or {}
            same = (prev.get("mst") == str(info.get("법령일련번호"))) and (prev.get("enforced") == str(info.get("시행일자")))
            same = same and prev.get("fmt") == FORMAT
            have = conn.execute("SELECT count(*) FROM articles WHERE law_id=?", (str(info.get("법령ID") or ""),)).fetchone()[0]
            book.setdefault(key, {})["checked_at"] = datetime.now(KST).isoformat(timespec="seconds")
            if same and have and not args.force:
                save_state(state)
                results.append({"law": name, "status": "unchanged", "articles": have})
                continue
            res = ingest_law(conn, name, info)
            if res.get("status") == "ok":
                stamp = datetime.now(KST).isoformat(timespec="seconds")
                book[key] = {"mst": res["mst"], "enforced": res["enforced"], "articles": res["articles"], "fmt": FORMAT,
                             "at": stamp, "checked_at": stamp}
                save_state(state)
            results.append(res)
            done += 1
            time.sleep(0.4)
        save_state(state)
        rebuild_fts(conn)
        totals = {
            "statutes": conn.execute("SELECT count(*) FROM statutes").fetchone()[0],
            "articles": conn.execute("SELECT count(*) FROM articles").fetchone()[0],
        }
    out = {"at": datetime.now(KST).isoformat(timespec="seconds"), "totals": totals, "results": results}
    if FAIL_STREAK >= FAIL_LIMIT:
        out["stopped"] = "circuit_breaker"
    elif DEADLINE is not None and time.monotonic() > DEADLINE:
        out["stopped"] = "deadline"
    (DATA / "statutes_articles_sync.json").write_text(
        json.dumps(out, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"totals": totals, "ok": sum(1 for r in results if r.get("status") == "ok"),
                      "failed": [r for r in results if r.get("status") not in ("ok", "unchanged")]},
                     ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
