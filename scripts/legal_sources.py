"""공식 원천 로더 (교차검증·콘텐츠 생성 공용).

- 법령 원문: legalize-kr (법제처 국가법령정보센터 법령을 법령별 Markdown으로 미러링한 공개 저장소)
- 판례 원장: 뉴스보드 legal 브랜치의 법제처 판례 아카이브 (연도별 gz)
- 언론 보도 판결: 뉴스보드 legal 브랜치 news/cases (월별 gz)

모든 원본은 .cache/ 에 하루 단위로 보관해 재실행 시 원천 서버에 다시 요청하지 않는다.
"""
from __future__ import annotations

import gzip
import json
import re
import sys
import time
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import law_names  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
CACHE = ROOT / ".cache"
KST = timezone(timedelta(hours=9))
UA = {"User-Agent": "letslaw-verifier/1.0"}
LEGALIZE_RAW = "https://raw.githubusercontent.com/legalize-kr/legalize-kr/main/kr"
LEGALIZE_API = "https://api.github.com/repos/legalize-kr/legalize-kr/contents/kr"
# 공식 법률 원장: 렛츠로 legal 브랜치가 소유 (WORKFLOW_HANDOFF.md). 뉴스보드 legal 브랜치는 예비 경로.
LEGAL_ROOT_ENV = "LETSLAW_LEGAL_ROOT"
LEGAL_REMOTES = [
    "https://raw.githubusercontent.com/pyw31337/law/legal/legal/v1",
    "https://raw.githubusercontent.com/pyw31337/news/legal/legal/v1",
]
NEWS_LEGAL = LEGAL_REMOTES[0]
MAX_AGE = 20 * 3600


def log(*a):
    print("[sources]", *a, file=sys.stderr)


def _get(url: str, timeout: int = 60) -> bytes | None:
    headers = dict(UA)
    # GitHub API 는 인증 없이 시간당 60회 — Actions 에서는 GITHUB_TOKEN 으로 5,000회 한도를 쓴다
    import os
    tok = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    if tok and url.startswith("https://api.github.com/"):
        headers["Authorization"] = f"Bearer {tok}"
    req = urllib.request.Request(url, headers=headers)
    for attempt in range(2):
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return None
            log("http", e.code, url)
        except Exception as e:  # noqa: BLE001
            log("fetch error", url, e)
        time.sleep(1 + attempt)
    return None


def legal_file(rel: str, timeout: int = 90) -> bytes | None:
    """공식 법률 원장 파일 (rel 예: 'lawgo/prec/2026.json.gz').
    LETSLAW_LEGAL_ROOT(Actions 체크아웃·iMac 미러)가 있으면 로컬을 먼저, 없으면 원격 원장을 순서대로 읽는다."""
    import os
    root = os.environ.get(LEGAL_ROOT_ENV)
    if root and (Path(root) / rel).is_file():
        return (Path(root) / rel).read_bytes()
    for i, base in enumerate(LEGAL_REMOTES):
        raw = cached(f"legal/{'' if i == 0 else 'mirror_'}{rel.replace('/', '_')}", f"{base}/{rel}", timeout)
        if raw:
            return raw
    return None


def cached(name: str, url: str, timeout: int = 60) -> bytes | None:
    p = CACHE / name
    if p.exists() and time.time() - p.stat().st_mtime < MAX_AGE:
        return p.read_bytes()
    data = _get(url, timeout)
    if data is not None:
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(data)
        return data
    if p.exists():  # 원천 장애 시 직전 사본 사용
        log("using stale cache", name)
        return p.read_bytes()
    return None


# ----------------------------------------------------------------------------- 법령
LAW_ALIAS = {**law_names.ABBR, **law_names.RENAMED}   # 단일 원본: scripts/reference/law_alias.json
ART_RE = re.compile(r"^#{2,6}\s*(제\d+조(?:의\d+)?)\s*(?:\(([^)]*)\))?\s*(.*)$")


def law_key(name: str) -> str:
    return re.sub(r"\s+", "", LAW_ALIAS.get(name, name))


_statutes: dict[str, dict | None] = {}
_tree: set | None | bool = False


def mirror_index() -> set | None:
    """legalize-kr kr/ 디렉터리 이름 집합. 미러에 없는 법령(law_missing)과 미러 범위 밖(not_mirrored)을 구분한다."""
    global _tree
    if _tree is not False:
        return _tree
    _tree = None
    root = cached("legalize_kr_root.json", "https://api.github.com/repos/legalize-kr/legalize-kr/git/trees/main")
    try:
        sha = next(t["sha"] for t in json.loads(root)["tree"] if t["path"] == "kr")
        sub = cached("legalize_kr_tree.json", f"https://api.github.com/repos/legalize-kr/legalize-kr/git/trees/{sha}")
        data = json.loads(sub)
        if not data.get("truncated"):
            _tree = {t["path"] for t in data["tree"]}
    except Exception as e:  # noqa: BLE001
        log("mirror index unavailable", e)
    return _tree


def _is_repealed(raw: bytes) -> bool:
    head = raw[:4000].decode("utf-8", "replace")
    return bool(re.search(r"이를 폐지한다", head)) and head.count("#####") <= 2


def statute(name: str) -> dict | None:
    """{'name','meta','articles':{'제3조': {'title','text'}},'body'} 또는 None(원문 없음).
    '○○법 시행령' / '○○법 시행규칙' 은 같은 법 디렉터리의 시행령.md·시행규칙.md 를 읽는다."""
    dm = re.match(r"^(.*?)\s*(시행령|시행규칙)$", name.strip())
    if dm:
        key = law_key(dm.group(1))
        ck = f"{key}|{dm.group(2)}"
        if ck in _statutes:
            return _statutes[ck]
        tree = mirror_index()
        raw = None
        if tree is None or key in tree:
            q = urllib.parse.quote(key)
            raw = cached(f"statutes/{key}/{dm.group(2)}.md", f"{LEGALIZE_RAW}/{q}/{urllib.parse.quote(dm.group(2) + '.md')}")
        _statutes[ck] = _parse_statute(raw, name) if raw else None
        return _statutes[ck]
    key = law_key(name)
    if key in _statutes:
        return _statutes[key]
    q = urllib.parse.quote(key)
    tree = mirror_index()
    if tree is not None and key not in tree:
        _statutes[key] = None
        return None
    raw = cached(f"statutes/{key}/법률.md", f"{LEGALIZE_RAW}/{q}/%EB%B2%95%EB%A5%A0.md")
    if raw is None or _is_repealed(raw):
        # 같은 이름으로 폐지·재제정된 법률(예: 근로기준법)이나 대통령령·규칙은 디렉터리 목록에서 고른다
        listing = cached(f"statutes/{key}/_list.json", f"{LEGALIZE_API}/{q}")
        try:
            files = [f["name"] for f in json.loads(listing or b"[]") if f["name"].endswith(".md")]
        except Exception:  # noqa: BLE001
            files = []
        files.sort(key=lambda f: (not f.startswith("법률"), "시행" in f, f == "법률.md"))
        for fn in files:
            cand = cached(f"statutes/{key}/{fn}", f"{LEGALIZE_RAW}/{q}/{urllib.parse.quote(fn)}")
            if cand and not _is_repealed(cand):
                raw = cand
                break
    if raw is None:
        _statutes[key] = None
        return None
    _statutes[key] = _parse_statute(raw, name)
    return _statutes[key]


def _parse_statute(raw: bytes, name: str) -> dict:
    text = raw.decode("utf-8", "replace")
    meta = {}
    m = re.match(r"^---\n(.*?)\n---\n", text, re.S)
    if m:
        for line in m.group(1).splitlines():
            if ":" in line and not line.startswith(" ") and not line.startswith("-"):
                k, v = line.split(":", 1)
                meta[k.strip()] = v.strip().strip("'")
    arts: dict[str, dict] = {}
    cur = None
    # 부칙 이후의 조문 번호는 본문과 겹치므로 본문만 파싱
    body = re.split(r"\n#{1,4}\s*부칙", text[m.end():] if m else text, maxsplit=1)[0]
    for line in body.splitlines():
        am = ART_RE.match(line)
        if am:
            cur = am.group(1)
            arts[cur] = {"title": (am.group(2) or "").strip(), "text": am.group(3).strip()}
        elif cur:
            arts[cur]["text"] += "\n" + line
    attachments = re.findall(r"제목:\s*(.+)", m.group(1).split("첨부파일:", 1)[1]) if m and "첨부파일:" in m.group(1) else []
    return {"name": meta.get("제목", name), "meta": meta, "articles": arts, "body": body, "attachments": attachments}


def norm_title(s: str) -> str:
    return re.sub(r"[\s·ㆍ,、.\-()]", "", s or "")


# ----------------------------------------------------------------------------- 판례 아카이브
def strip_html(s: str) -> str:
    s = re.sub(r"<br\s*/?>", "\n", s or "")
    s = re.sub(r"<[^>]+>", "", s)
    return re.sub(r"[ \t]+", " ", s).strip()


def prec_archive(years=None) -> list[dict]:
    now = datetime.now(KST)
    years = years or range(2017, now.year + 1)
    out = []
    for y in years:
        raw = legal_file(f"lawgo/prec/{y}.json.gz")
        if not raw:
            continue
        try:
            arr = json.loads(gzip.decompress(raw))
        except Exception as e:  # noqa: BLE001
            log("archive parse failed", y, e)
            continue
        for r in arr:
            m, s = r.get("meta") or {}, r.get("summary") or {}
            seq = m.get("판례일련번호") or str(r.get("id", "")).split(":")[-1]
            out.append({
                "id": f"prec:{seq}",
                "case_no": (m.get("사건번호") or "").replace(" ", ""),
                "case_name": m.get("사건명") or "",
                "court": m.get("법원명") or "",
                "case_type": m.get("사건종류명") or "",
                "date": m.get("선고일자") or "",
                "kind": m.get("판결유형") or "",
                "issue": strip_html(s.get("판시사항", "")),
                "gist": strip_html(s.get("판결요지", "")),
                "refs": strip_html(s.get("참조조문", "")),
                "ref_cases": strip_html(s.get("참조판례", "")),
                "url": f"https://www.law.go.kr/LSW/precInfoP.do?precSeq={seq}",
            })
    log("prec archive", len(out))
    return out


def news_cases(months: int = 2) -> list[dict]:
    now = datetime.now(KST)
    out = []
    y, m = now.year, now.month
    seen = set()
    for _ in range(months):
        rel = f"news/cases/{y}-{m:02d}.json.gz"
        # 보도 판결은 뉴스보드(legal.yml --articles-only)가 매일 수집하고, 렛츠로 legal 브랜치는 공식 원장만 받는다
        # (--official-only). 렛츠로 쪽 파일은 2026-12-05 에 멈춰 있으므로 두 원장을 합치고 출처 URL 로 중복을 없앤다.
        blobs = [legal_file(rel, timeout=60),
                 cached(f"legal/newsboard_{rel.replace('/', '_')}", f"{LEGAL_REMOTES[1]}/{rel}", 60)]
        for raw in blobs:
            if not raw:
                continue
            try:
                for c in json.loads(gzip.decompress(raw)):
                    key = c.get("id") or ((c.get("sources") or [""])[0])
                    srcs = set(c.get("sources") or [])
                    if key in seen or (srcs and srcs & seen):
                        continue
                    seen.add(key)
                    seen |= srcs
                    c["_month"] = f"{y}-{m:02d}"
                    out.append(c)
            except Exception as e:  # noqa: BLE001
                log("news cases parse failed", y, m, e)
        m -= 1
        if m == 0:
            y, m = y - 1, 12
    return out


STATUTE_REF_RE = re.compile(r"([가-힣][가-힣ㆍ·\s]{0,40}?(?:법률|법|규칙|령|특례법|특별법))\s*(제\d+조(?:의\d+)?)")


def parse_refs(text: str) -> list[tuple[str, str]]:
    """'민법 제245조 제2항, 제741조' 같은 참조조문 문자열 → [(법명, 조)]. 법명 생략 시 직전 법명 사용."""
    out, last = [], None
    text = re.sub(r"\([^()]*\)", "", text or "")  # (2014. 1. 1. 법률 제12173호로 개정되기 전의 것)
    text = re.sub(r"\[\d+\]", "/", text)
    for part in re.split(r"[,/]|\n", text):
        part = part.strip()
        m = STATUTE_REF_RE.search(part)
        if m:
            last = re.sub(r"^(구|舊)\s*", "", m.group(1)).strip()
            out.append((last, m.group(2)))
        else:
            a = re.search(r"(제\d+조(?:의\d+)?)", part)
            if a and last:
                out.append((last, a.group(1)))
    return out


# ----------------------------------------------------------------------------- 보도 판결 형량 상한
# 언론 보도에서 읽은 형량(개월)이 그 죄명으로 가능한 최대치를 넘으면 죄명 분류나 숫자 판독이 틀린 것이다.
# 유기징역은 경합범 가중을 해도 50년(600개월)을 넘지 못한다 (형법 제42조).
# 죄명별 상한 = 법정형 상한 × 1.5(특수·경합 가중) — 보수적으로 잡아 정상 판결을 걸러내지 않도록 한다.
SENTENCE_CAP_MONTHS = {
    "공무집행방해": 135,     # 형법 제136조 5년 → 특수(제144조) 1.5배 7.5년 → 경합 가중 11.25년
    "선거·정치자금": 180,    # 공직선거법·정치자금법 상한 7~10년대 → 경합 가중 여유
    "명예훼손": 126,        # 정보통신망법 제70조② 7년 × 1.5
}
GENERIC_CAP_MONTHS = 600  # 형법 제42조 유기징역 가중 상한 50년


def sentence_cap(charge: str) -> int:
    return SENTENCE_CAP_MONTHS.get(charge or "", GENERIC_CAP_MONTHS)


def sentence_status(charge: str, months: int) -> str:
    """'ok' | 'exceeds' — 보도 형량이 죄명의 법정형 안에 있는지.
    600개월(50년)을 넘는 값은 국내 유기징역으로 불가능하다: 외국 법원 판결(예: '징역 200년')이거나 판독 오류."""
    if months > GENERIC_CAP_MONTHS:
        return "exceeds"
    return "ok" if months <= sentence_cap(charge) else "exceeds"


# ----------------------------------------------------------------------------- 별표
# 조문이 '별표'로 넘긴 기준(예: 층간소음 39dB)은 법령 미러에 PDF 이름만 있다. 법제처 API 는 별표 본문을 글자로 준다.
# 받은 본문은 data/ 에 남겨, 법제처에 접속하지 못하는 GitHub 러너에서도 같은 근거로 대조한다.
APPENDIX = ROOT / "data" / "statute_appendix.json"
DRF = "http://www.law.go.kr/DRF"


def _digits(v) -> str:
    return re.sub(r"\D", "", str(v or ""))


def _drf(path: str) -> dict:
    import os
    oc = (os.environ.get("LAW_OC") or "pyw31337").strip().split("@")[0]
    # law.go.kr DRF 는 등록 도메인을 Referer 로 확인한다(legal/collect.py 와 같음)
    req = urllib.request.Request(f"{DRF}/{path}&type=JSON&OC={oc}",
                                 headers={**UA, "Referer": "https://pyw31337.github.io/"})
    with urllib.request.urlopen(req, timeout=20) as r:
        return json.loads(r.read())


def _flat(v) -> str:
    return "\n".join(_flat(x) for x in v) if isinstance(v, list) else str(v or "")


def _fetch_appendix(name: str) -> dict | None:
    from urllib.parse import quote
    rows = _drf(f"lawSearch.do?target=law&query={quote(name)}").get("LawSearch", {}).get("law") or []
    rows = [rows] if isinstance(rows, dict) else rows
    row = next((r for r in rows if law_key(r.get("법령명한글", "")) == law_key(name)), None)
    if not row:
        return None
    units = (_drf(f"lawService.do?target=law&MST={row['법령일련번호']}").get("법령", {}).get("별표") or {}).get("별표단위") or []
    units = [units] if isinstance(units, dict) else units
    items = [{"title": _flat(u.get("별표제목")), "text": _flat(u.get("별표내용"))} for u in units if u.get("별표구분") == "별표"]
    return {"enforced": _digits(row.get("시행일자")), "mst": str(row["법령일련번호"]), "items": items,
            "fetched_at": datetime.now(KST).date().isoformat()} if items else None


def appendix(name: str, enforced: str) -> list[dict]:
    """법령 별표 본문. enforced(미러의 현행 시행일)와 같은 판만 돌려준다 — 개정 전 별표로 '일치'라고 하지 않는다."""
    saved = json.loads(APPENDIX.read_text(encoding="utf-8")) if APPENDIX.exists() else {}
    want = _digits(enforced)
    got = saved.get(name)
    if not got or got["enforced"] != want:
        try:
            got = _fetch_appendix(name)
        except Exception as e:  # noqa: BLE001 — 접속 실패면 '확인 불가'로 남긴다
            log("appendix", name, type(e).__name__)
            return []
        if got:
            saved[name] = got
            APPENDIX.write_text(json.dumps(saved, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return got["items"] if got and want and got["enforced"] == want else []
