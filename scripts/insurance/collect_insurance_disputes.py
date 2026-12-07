#!/usr/bin/env python3
"""보험 지급사례·지급분쟁 수집기 (렛츠로 → 렛츠인슈).

수집 원천(공식 1차 자료만)
 1. 금융감독원 금융분쟁조정위원회 조정결정례 (fss.or.kr B0000390, 권역=보험)
    - 목록의 제목·유형·등록일 + 첨부 HWP(조정결정서) 원문 텍스트
 2. 금융감독원 분쟁조정사례 (fss.or.kr fncCnflCase, 권역=보험) — 소비자가 이해하기 쉬운 사례
 3. 법원 판례 중 보험 관련 (law.go.kr 아카이브, legal 브랜치) — 판시사항 요지

원칙
 - 원문을 왜곡하지 않는다: 결정서의 주문·쟁점·판단 구절을 그대로 옮기고 출처 URL을 남긴다.
 - 조정결정서는 당사자·보험사 이름을 원문이 ●●/◎◎로 비공개 처리한다. 우리가 추정해 채우지 않고
   insurer 필드는 null + insurer_note 로 그 사실을 적는다.
 - 증분 수집: data/insurance_disputes_seen.json 에 원천별 id 체크포인트를 두고 새 항목만 받는다.
 - 로컬 우선: 결과 JSON은 저장소 파일로 먼저 쓰고, 프런트가 읽는다(외부 서비스 저장 없음).

사용
  python3 scripts/insurance/collect_insurance_disputes.py --decisions 120 --cases 80
  python3 scripts/insurance/collect_insurance_disputes.py --court-only
"""
from __future__ import annotations

import argparse
import gzip
import html as _html
import io
import json
import re
import subprocess
import sys
import tarfile
import tempfile
from datetime import date, datetime, timezone
from pathlib import Path

import requests
import urllib3

urllib3.disable_warnings()
ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "data"
OUT = DATA / "insurance_disputes_db.json"
SEEN = DATA / "insurance_disputes_seen.json"
WORK = ROOT / "work" / "disputes"

UA = {
    "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0 Safari/537.36",
    "Accept-Language": "ko-KR,ko;q=0.9",
}
FSS = "https://www.fss.or.kr"

CATEGORY_RULES = [
    ("실손", r"실손|비급여|도수치료|의료비"),
    ("암·진단비", r"암|진단비|진단보험|중대질병|뇌|심장"),
    ("간병·치매", r"간병|치매|요양|장기요양"),
    ("자동차", r"자동차|운전자|교통사고|자배법|대물|대인|자기차량|트럭|화물|이륜"),
    ("화재·배상책임", r"화재|배상책임|누수|일상생활|시설소유|영업배상"),
    ("종신·연금", r"종신|연금|변액|해약환급금"),
    ("상해·질병", r"상해|질병|수술|입원|장해|후유|사망"),
]
TOPIC_RULES = [
    ("고지의무", r"고지의무|알릴의무|계약 전 알릴"),
    ("면책·감액", r"면책|감액|지급제한"),
    ("지급거절", r"부지급|지급거절|지급하지 않"),
    ("계약해지", r"해지|무효"),
    ("약관해석", r"해석|약관에 해당|보장 여부|인정 여부"),
    ("장해판정", r"장해|후유|지급률"),
]

OUTCOME_RULES = [
    ("지급", r"지급하라|지급할 것을|보험금을 지급|지급하도록"),
    ("부지급", r"부지급|지급거절|지급하지 않|면책"),
    ("조정성립", r"조정|합의|권고|수용"),
    ("각하·기각", r"각하|기각|청구를 배척"),
]


def log(*a):
    print(*a, flush=True)


def get(url: str, timeout: int = 45) -> requests.Response:
    return requests.get(url, headers=UA, timeout=timeout, verify=False)


def strip_tags(s: str) -> str:
    s = re.sub(r"<script.*?</script>", " ", s, flags=re.S | re.I)
    s = re.sub(r"<style.*?</style>", " ", s, flags=re.S | re.I)
    s = re.sub(r"<[^>]+>", " ", s)
    return re.sub(r"\s+", " ", _html.unescape(s)).strip()


def parse_list(html: str) -> list[dict]:
    rows = []
    for tr in re.findall(r"<tr[^>]*>(.*?)</tr>", html, re.S)[1:]:
        cells = [strip_tags(c) for c in re.findall(r"<t[dh][^>]*>(.*?)</t[dh]>", tr, re.S)]
        if len(cells) < 4:
            continue
        links = re.findall(r'href="([^"]+)"', tr)
        view = next((h for h in links if "view.do" in h), None)
        attach = next((h for h in links if "fileDown.do" in h), None)
        fname = None
        m = re.search(r'class="btn-attach-download"[^>]*>(.*?)</a>', tr, re.S)
        if m:
            fname = strip_tags(m.group(1))
        title = strip_tags(m.group(1)) if m else ""
        am = re.search(r'<a[^>]*href="[^"]*view\.do[^"]*"[^>]*>(.*?)</a>', tr, re.S)
        if am:
            title = strip_tags(am.group(1))
        date_cell = next((c for c in cells if re.fullmatch(r"\d{4}-\d{2}-\d{2}", c)), "")
        dept_idx = 4 if any(re.search(r"국$|실$|관$|팀$", c) for c in cells[4:5]) else None
        rows.append({
            "num": cells[0], "region": cells[1], "type": cells[2] if len(cells) > 2 else "",
            "title": title or (cells[3] if len(cells) > 3 else ""),
            "dept": cells[dept_idx] if dept_idx else "",
            "date": date_cell,
            "view": view, "attach": attach, "filename": fname,
        })
    return rows


def list_decisions(since_year: int, max_items: int) -> list[dict]:
    out = []
    if max_items == 0:
        return out
    for page in range(1, 60):
        url = f"{FSS}/fss/bbs/B0000390/list.do?menuNo=201193&cl1Cd=B&pageIndex={page}"
        r = get(url)
        if r.status_code != 200:
            log(f"decisions list page {page}: HTTP {r.status_code}")
            break
        rows = [x for x in parse_list(r.text) if x["region"].startswith("보험")]
        if not rows:
            break
        stop = False
        for row in rows:
            y = int((row["date"] or "0")[:4] or 0) if (row["date"] or "")[:4].isdigit() else 0
            if y and y < since_year:
                stop = True
                continue
            out.append(row)
            if max_items and len(out) >= max_items:
                stop = True
                break
        log(f"decisions page {page}: +{len(rows)} (total {len(out)})")
        if stop:
            break
    return out


def list_cases(since_year: int, max_items: int) -> list[dict]:
    out = []
    if max_items == 0:
        return out
    for page in range(1, 30):
        url = f"{FSS}/fss/job/fncCnflCase/list.do?menuNo=201195&pageIndex={page}"
        r = get(url)
        if r.status_code != 200:
            break
        rows = [x for x in parse_list(r.text) if x["region"].startswith("보험")]
        if not rows:
            break
        stop = False
        for row in rows:
            y = int((row["date"] or "0")[:4] or 0) if (row["date"] or "")[:4].isdigit() else 0
            if y and y < since_year:
                stop = True
                continue
            out.append(row)
            if max_items and len(out) >= max_items:
                stop = True
                break
        log(f"cases page {page}: +{len(rows)} (total {len(out)})")
        if stop:
            break
    return out


def hwp_text(attach_url: str, name: str) -> str:
    WORK.mkdir(parents=True, exist_ok=True)
    ext = ".pdf" if (name or "").lower().endswith(".pdf") else ".hwp"
    dest = WORK / (re.sub(r"[^\w.-]", "_", (name or "doc").rsplit(".", 1)[0])[:60] + ext)
    if not dest.exists():
        r = get(FSS + attach_url if attach_url.startswith("/") else attach_url, timeout=90)
        if r.status_code != 200 or len(r.content) < 2000:
            return ""
        dest.write_bytes(r.content)
    cache = dest.with_suffix(dest.suffix + ".txt")
    if cache.exists():
        return cache.read_text(encoding="utf-8", errors="ignore")
    if dest.suffix.lower() == ".pdf":
        try:
            p = subprocess.run(["pdftotext", "-layout", str(dest), "-"], capture_output=True, text=True, timeout=120)
            cache.write_text(p.stdout, encoding="utf-8")
            return p.stdout
        except Exception:  # noqa: BLE001
            return ""
    try:
        p = subprocess.run(["rhwp", "export-text", str(dest), "--json"], capture_output=True, text=True, timeout=180)
        d = json.loads(p.stdout)
        txt = "\n".join(pg.get("text", "") for pg in d.get("pages", []))
        cache.write_text(txt, encoding="utf-8")
        return txt
    except Exception as e:  # noqa: BLE001
        log(f"  ! hwp text failed {name}: {type(e).__name__}")
        return ""


def clean_doc(text: str) -> str:
    t = text.replace("\u2007", " ").replace("\xa0", " ")
    t = re.sub(r"[ \t]+", " ", t)
    t = re.sub(r"\n{3,}", "\n\n", t)
    # 페이지 표식 제거
    t = re.sub(r"\n\s*-\s*\d+\s*-\s*\n", "\n", t)
    return t.strip()


def section(text: str, start_pat: str, end_pats: list[str], limit: int = 900) -> str:
    m = re.search(start_pat, text)
    if not m:
        return ""
    seg = text[m.end():]
    for ep in end_pats:
        m2 = re.search(ep, seg)
        if m2 and m2.start() > 20:
            seg = seg[: m2.start()]
    seg = re.sub(r"\s+", " ", seg).strip()
    return seg[:limit]


def categorize(title: str, extra: str = "") -> str:
    # 제목의 유형 표기를 우선한다(예: 자동차보험(대인) 사례가 본문 의료비 언급 때문에 실손으로 가지 않게).
    for name, pat in CATEGORY_RULES:
        if re.search(pat, title):
            return name
    for name, pat in CATEGORY_RULES:
        if re.search(pat, extra):
            return name
    return "기타"


def outcome_of(text: str, title: str = "") -> str:
    """주문(첫 200자)에서 결과를 읽는다. 원문은 '지 급하라'처럼 자간이 벌어져 있어 공백을 지우고 본다."""
    order = section(text, r"주\s*문", [r"신\s*청\s*취\s*지", r"이\s*유"], 400)
    o = re.sub(r"\s+", "", order)[:220]
    if re.search(r"기각|각하", o):
        return "각하·기각"
    if re.search(r"지급하라|지급할것을|지급하도록|지급하고", o):
        return "지급"
    if re.search(r"부지급|지급하지않", o):
        return "부지급"
    if re.search(r"부지급|지급거절|지급받지못", re.sub(r"\s+", "", title)):
        return "부지급"
    if re.search(r"지급받은|지급된|지급사례", re.sub(r"\s+", "", title)):
        return "지급"
    return "판단"


def tags_of(text: str) -> list[str]:
    return [name for name, pat in TOPIC_RULES if re.search(pat, text)]


def insurer_of(text: str) -> tuple[str | None, str]:
    m = re.search(r"피\s*신\s*청\s*인\s*([^\n]{0,40})", text)
    if not m:
        return None, "원문에 피신청인 표기가 없습니다."
    raw = re.sub(r"\s+", " ", m.group(1)).strip()
    if re.search(r"[●◎○△▲]", raw):
        return None, "원문이 보험사명을 ●●·◎◎로 비공개 처리해 귀속을 알 수 없습니다."
    for nm in ["삼성화재", "현대해상", "DB손해보험", "KB손해보험", "메리츠화재", "한화손해보험", "롯데손해보험",
               "흥국화재", "MG손해보험", "NH손해보험", "AIG손해보험", "하나손해보험", "삼성생명", "한화생명",
               "교보생명", "농협생명", "메트라이프생명", "KDB생명", "DB생명", "흥국생명", "동양생명",
               "미래에셋생명", "라이나생명", "푸본현대생명", "신한라이프", "ABL생명", "iM라이프생명",
               "KB라이프생명", "IBK연금보험", "처브라이프", "하나생명", "카디프생명"]:
        if nm in raw:
            return nm, "원문 피신청인 표기에서 확인."
    return None, f"피신청인 표기 '{raw[:30]}'에서 보험사명을 확정하지 못했습니다."


def build_decision(row: dict, text: str) -> dict:
    t = clean_doc(text)
    title = row["title"]
    order = section(t, r"주\s*문", [r"신\s*청\s*취\s*지", r"이\s*유"], 500)
    facts = section(t, r"1\.\s*기초\s*사실|【?\s*기초\s*사실", [r"2\.\s*쟁점|나\.\s*쟁점|3\.\s*판단"], 900)
    if not facts:
        facts = section(t, r"이\s*유", [r"쟁점", r"판단"], 700)
    issue = section(t, r"쟁점", [r"판단", r"결론", r"3\."], 800)
    ruling = section(t, r"3\.\s*판단|다\.\s*판단|라\.\s*판단", [r"결\s*론", r"이상과 같이"], 900)
    insurer, note = insurer_of(t)
    return {
        "id": f"fss-decision-{row['num']}",
        "source": "fss_decision",
        "source_name": "금융감독원 금융분쟁조정위원회 조정결정례",
        "title": title,
        "date": row["date"],
        "type": row["type"],
        "category": categorize(title, facts[:300]),
        "tags": tags_of(f"{title} {facts}"),
        "outcome": outcome_of(t, title),
        "case_no": (re.search(r"제\s*(\d{4})\s*-\s*\d+\s*호", t) or [None, None])[0] if False else row["num"],
        "insurer": insurer,
        "insurer_note": note,
        "order": order,
        "summary": facts,
        "issue": issue,
        "ruling": ruling,
        "legal_basis": "",
        "url": FSS + row["view"] if row.get("view") else "",
        "attachment_url": FSS + row["attach"] if row.get("attach") else "",
        "attachment_name": row.get("filename") or "",
        "text_chars": len(t),
    }


def build_case(row: dict, text: str) -> dict:
    t = clean_doc(text)
    title = row["title"]
    insurer, note = insurer_of(t)
    return {
        "id": f"fss-case-{row['num']}",
        "source": "fss_case",
        "source_name": "금융감독원 분쟁조정사례",
        "title": title,
        "date": row["date"],
        "type": row["type"],
        "category": categorize(title, ""),
        "tags": tags_of(f"{title} {t[:1500]}"),
        "outcome": outcome_of(t, title) if t else ("부지급" if re.search(r"부지급|지급받지 못", title) else "사례"),
        "insurer": insurer,
        "insurer_note": note,
        "summary": re.sub(r"\s+", " ", t)[:1200],
        "issue": section(t, r"쟁점", [r"판단", r"결론"], 700),
        "order": "",
        "ruling": section(t, r"판단|결론", [r"참고", r"※"], 800),
        "legal_basis": "",
        "url": FSS + row["view"] if row.get("view") else "",
        "attachment_url": FSS + row["attach"] if row.get("attach") else "",
        "attachment_name": row.get("filename") or "",
        "text_chars": len(t),
    }


COURT_KEYWORDS = r"보험금|보험계약|보험자|보험회사|생명보험|손해보험|실손|진단비|면책|고지의무|자동차보험|보험료"


def court_cases(limit: int = 200) -> list[dict]:
    """legal 브랜치 아카이브에서 보험 관련 판례를 뽑는다."""
    WORK.mkdir(parents=True, exist_ok=True)
    arch = WORK / "legal"
    arch.mkdir(parents=True, exist_ok=True)
    if not (arch / "legal" / "v1" / "lawgo" / "prec").exists():
        try:
            subprocess.run(["git", "fetch", "origin", "legal", "--depth", "1", "-q"], cwd=ROOT, check=True, timeout=300)
            head = subprocess.run(["git", "rev-parse", "FETCH_HEAD"], cwd=ROOT, capture_output=True, text=True, check=True).stdout.strip()
            with open(arch / "archive.tar", "wb") as fh:
                subprocess.run(["git", "archive", head, "legal/v1/lawgo/prec"], cwd=ROOT, stdout=fh, check=True, timeout=600)
            with tarfile.open(arch / "archive.tar") as tf:
                tf.extractall(arch)
        except Exception as e:  # noqa: BLE001
            log(f"court archive unavailable: {type(e).__name__} {e}")
            return []
    out = []
    for gz in sorted((arch / "legal" / "v1" / "lawgo" / "prec").glob("*.json.gz"), reverse=True):
        try:
            items = json.loads(gzip.open(gz, "rt", encoding="utf-8").read())
        except Exception:  # noqa: BLE001
            continue
        if isinstance(items, dict):
            items = items.get("items") or []
        for it in items:
            meta = it.get("meta") or {}
            summ = it.get("summary") or {}
            name = meta.get("사건명") or ""
            holding = re.sub(r"<[^>]+>", " ", summ.get("판시사항") or "")
            holding = re.sub(r"\s+", " ", holding).strip()
            if not name and not holding:
                continue
            hay = f"{name} {holding[:1500]}"
            if not re.search(COURT_KEYWORDS, hay):
                continue
            if not re.search(r"보험", hay):
                continue
            if len(holding) < 80:
                continue
            # 보험 분쟁과 무관한 형사·조세 사건을 걸러낸다: 본문에 보험계약/보험금/보험자 등 핵심어가 있어야 한다.
            core = len(re.findall(r"보험금|보험계약|보험자|보험회사|보험가입|보험료|보험사고|보험약관|피보험자", holding))
            if core < 2 and not re.search(r"보험", name):
                continue
            # 보험이 사건의 중심인지: 판시사항 첫머리에 보험 쟁점이 있어야 한다.
            if not re.search(r"보험금|보험계약|보험자|피보험자|보험회사|보험약관|보험가입", holding[:420]):
                continue
            # 보험 분쟁이 아닌 사건(조세·배당·집행이의 등)은 제외
            if re.search(r"법인세|배당이의|채무부존재확인|집행에관한이의|범인도피|사기|횡령|배임|위반|도피|폭행|상해", name) and not re.search(r"보험금|보험계약", name):
                continue
            date_s = meta.get("선고일자") or ""
            pid = meta.get("판례일련번호") or it.get("id", "").replace("prec:", "")
            out.append({
                "id": f"court-{pid}",
                "source": "court",
                "source_name": "법원 판례(law.go.kr)",
                "title": name or "판례",
                "date": date_s.replace(".", "-").rstrip("-") if date_s else "",
                "type": meta.get("사건종류명") or "",
                "category": categorize(f"{name} {holding[:400]}", ""),
                "tags": tags_of(f"{name} {holding[:800]}"),
                "outcome": "판결",
                "case_no": meta.get("사건번호") or "",
                "court": meta.get("법원명") or "",
                "insurer": None,
                "insurer_note": "판례 원문은 사건명·판시사항 중심이라 보험사 귀속이 드러나지 않는 경우가 많습니다.",
                "summary": holding[:900],
                "issue": "",
                "order": "",
                "ruling": holding[:1200],
                "legal_basis": re.sub(r"\s+", " ", summ.get("참조조문") or "").strip()[:300],
                "url": f"https://www.law.go.kr/LSW/precInfoP.do?precSeq={pid}",
                "attachment_url": "",
                "text_chars": len(holding),
            })
            if len(out) >= limit:
                return out
    return out


def flush(cases: list[dict], prev_cases: dict) -> None:
    """중간 저장 — 실행이 길어져도 진행분을 잃지 않는다."""
    have = {c["id"] for c in cases}
    merged = list(cases) + [c for cid, c in prev_cases.items() if cid not in have]
    doc = {
        "schema": "letslaw.insurance_disputes.v1",
        "updated_at": datetime.now(timezone.utc).isoformat(),
        "as_of": date.today().isoformat(),
        "partial": True,
        "cases": merged,
    }
    DATA.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(doc, ensure_ascii=False, indent=1), encoding="utf-8")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--since", type=int, default=2015)
    ap.add_argument("--decisions", type=int, default=120)
    ap.add_argument("--cases", type=int, default=80)
    ap.add_argument("--court", type=int, default=200)
    ap.add_argument("--court-only", action="store_true")
    ap.add_argument("--no-text", action="store_true", help="HWP 원문 텍스트 없이 목록만")
    ap.add_argument("--flush-every", type=int, default=12)
    args = ap.parse_args()

    prev = {}
    if OUT.exists():
        try:
            prev = json.loads(OUT.read_text(encoding="utf-8"))
        except Exception:  # noqa: BLE001
            prev = {}
    prev_cases = {c["id"]: c for c in prev.get("cases", [])}

    cases: list[dict] = []
    if not args.court_only:
        decisions = list_decisions(args.since, args.decisions)
        log(f"decisions: {len(decisions)}")
        for i, row in enumerate(decisions, 1):
            cid = f"fss-decision-{row['num']}"
            old = prev_cases.get(cid)
            if old and (old.get("text_chars") or 0) > 0:
                cases.append(old)
                continue
            text = "" if args.no_text or not row.get("attach") else hwp_text(row["attach"], row.get("filename") or cid)
            cases.append(build_decision(row, text))
            if i % 5 == 0:
                log(f"  decision {i}/{len(decisions)} ({row['num']}) text={len(text)}")
            if args.flush_every and i % args.flush_every == 0:
                flush(cases, prev_cases)

        case_rows = list_cases(args.since, args.cases)
        log(f"cases: {len(case_rows)}")
        for i, row in enumerate(case_rows, 1):
            cid = f"fss-case-{row['num']}"
            old = prev_cases.get(cid)
            if old and (old.get("text_chars") or 0) > 0:
                cases.append(old)
                continue
            text = "" if args.no_text or not row.get("attach") else hwp_text(row["attach"], row.get("filename") or cid)
            cases.append(build_case(row, text))
            if i % 5 == 0:
                log(f"  case {i}/{len(case_rows)} ({row['num']}) text={len(text)}")
            if args.flush_every and i % args.flush_every == 0:
                flush(cases, prev_cases)

    court = court_cases(args.court) if args.court else []
    log(f"court: {len(court)}")
    cases.extend(court)

    # 이전 수집분 중 이번 목록에 없는 항목도 보존(증분 누적).
    # 단, 이번에 법원 판례를 다시 뽑았다면 필터에서 빠진 판례는 제거한다.
    have = {c["id"] for c in cases}
    court_ids = {c["id"] for c in court}
    for cid, c in prev_cases.items():
        if cid in have:
            continue
        if args.court and c.get("source") == "court" and cid not in court_ids:
            continue
        cases.append(c)
    # id 중복 제거(최신 우선)
    uniq = {}
    for c in cases:
        uniq[c["id"]] = c
    cases = list(uniq.values())

    def dkey(c):
        return c.get("date") or ""

    cases.sort(key=dkey, reverse=True)
    counts = {}
    for c in cases:
        counts[c["source"]] = counts.get(c["source"], 0) + 1
    doc = {
        "schema": "letslaw.insurance_disputes.v1",
        "updated_at": datetime.now(timezone.utc).isoformat(),
        "as_of": date.today().isoformat(),
        "sources": [
            {"key": "fss_decision", "name": "금융감독원 금융분쟁조정위원회 조정결정례", "url": f"{FSS}/fss/bbs/B0000390/list.do?menuNo=201193"},
            {"key": "fss_case", "name": "금융감독원 분쟁조정사례", "url": f"{FSS}/fss/job/fncCnflCase/list.do?menuNo=201195"},
            {"key": "court", "name": "법원 판례(law.go.kr)", "url": "https://www.law.go.kr/precSc.do"},
        ],
        "notice": (
            "원문(금융분쟁조정위원회 조정결정서·분쟁조정사례·법원 판결)을 요약 없이 발췌해 옮긴 자료입니다. "
            "조정결정서는 원문이 당사자와 보험사명을 ●●·◎◎로 비공개 처리하므로 보험사 귀속은 원문에 없습니다. "
            "결과 표기는 결정문 주문 문구에서 기계적으로 뽑은 것으로, 개별 사건의 최종 법적 판단을 대신하지 않습니다."
        ),
        "counts": {"total": len(cases), **counts},
        "cases": cases,
    }
    DATA.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(doc, ensure_ascii=False, indent=1), encoding="utf-8")
    log(f"wrote {OUT} · {len(cases)} cases {counts}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
