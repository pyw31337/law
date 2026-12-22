#!/usr/bin/env python3
"""scripts/legal/extra.py — 위원회 결정·특별행정심판(조세·해양안전)·행정규칙·자치법규·별표서식을 legal 브랜치에 모은다.

  python scripts/legal/extra.py <legal 체크아웃> [--deadline-minutes 35] [--workers 4]

legal/v1/extra/
  state.json                 대상별 목록 진행 쪽·공식 건수·본문 건수
  <target>/list/<연도>.json.gz   {일련번호: [제목, 번호, 날짜, 기관]}
                                 행정규칙·자치법규는 뒤에 [규칙 ID, 현행/연혁], 별표·서식은 [파일 번호, 딸린 법령 이름]이 더 붙는다
  <target>/next/                 목록을 처음부터 다시 훑는 동안의 임시 묶음. 다 받으면 list 를 대신한다(없어진 자료가 빠진다)
  <target>/text/<묶음>.json.gz   {일련번호: 요지 앞부분}. 묶음 = 일련번호 // 2000, 본문이 없으면 ""
  <target>/links.json.gz         {일련번호: 원문 화면 번호}. 원문 주소가 일련번호와 다른 위원회(DOC_LINK)만

목록을 먼저 끝까지 받고(중단하면 그 쪽부터), 남은 시간에 요지를 최신 일련번호부터 채운다. 전문은 수 GB 라 보관하지 않고
화면에서 공식 원문으로 잇는다. 당사자·위원 이름 칸은 저장하지 않는다. 접속 실패는 '본문 없음'으로 적지 않는다.
"""
from __future__ import annotations

import argparse
import gzip
import html
import json
import re
import shutil
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from statutes import KST, Api, Stop, Unreachable, now, patient, warn  # noqa: E402

PAGE = 100
CHUNK = 2000
TEXT_MAX = 1200
# 대상: (화면 유형, 기관 이름, 분야, 제목 칸, 번호 칸, 날짜 칸, 요지로 쓸 칸 순서). 분야가 빈 것은 이름·부처로 정한다
TARGETS = {
    "nlrc": ("comm", "노동위원회", "노동·산업안전", "제목", "사건번호", "등록일", ("판정요지", "판정사항")),
    "ftc": ("comm", "공정거래위원회", "행정·조세", "사건명", "결정번호", "결정일자", ("주문", "결정요지", "이유")),
    "ppc": ("comm", "개인정보보호위원회", "IT·지식재산", "안건명", "의안번호", "의결일", ("주문", "주요내용", "이유")),
    "nhrck": ("comm", "국가인권위원회", "헌법·선거", "사건명", "사건번호", "의결일자", ("판단요지", "결정요지", "주문")),
    "iaciac": ("comm", "산업재해보상보험재심사위원회", "노동·산업안전", "사건", "사건번호", "의결일자", ("쟁점", "주문", "이유")),
    "sfc": ("comm", "증권선물위원회", "행정·조세", "안건명", "의결번호", "", ("조치내용", "조치이유")),
    "kcc": ("comm", "방송미디어통신위원회", "IT·지식재산", "안건명", "안건번호", "의결일자", ("주문", "이유")),
    "fsc": ("comm", "금융위원회", "행정·조세", "안건명", "의결번호", "", ("조치내용", "조치이유")),
    "acr": ("comm", "국민권익위원회", "행정·조세", "제목", "의안번호", "의결일", ("주문", "이유")),
    "ecc": ("comm", "중앙환경분쟁조정위원회", "교통·손해배상", "사건명", "의결번호", "", ("사건의개요", "주문")),
    "eiac": ("comm", "고용보험심사위원회", "노동·산업안전", "사건명", "사건번호", "의결일자", ("개요", "주문", "이유")),
    "oclt": ("comm", "중앙토지수용위원회", "민사·부동산", "제목", "", "", ("판단", "관련규정")),
    "licbyl": ("form", "", "", "별표명", "", "공포일자", ()),
    "admbyl": ("form", "", "", "별표명", "", "발령일자", ()),
    "ordin": ("ordin", "", "", "자치법규명", "공포번호", "공포일자", ()),
    "ordinbyl": ("form", "", "", "별표명", "", "공포일자", ()),
    "admrul": ("rule", "", "", "행정규칙명", "발령번호", "발령일자", ("조문내용",)),
    "kmstSpecialDecc": ("spec", "해양안전심판원", "교통·손해배상", "사건명", "재결번호", "의결일자", ("주문", "이유")),
    "ttSpecialDecc": ("spec", "조세심판원", "행정·조세", "사건명", "청구번호", "의결일자", ("재결요지", "주문", "이유")),
}
DOC_LINK = {"iaciac", "sfc", "kcc", "fsc", "ecc", "eiac", "oclt"}
# 개정되면 옛 판이 목록에서 빠지는 자료는 이 간격으로 처음부터 다시 훑어 없어진 것을 걷어 낸다
RESCAN_DAYS = {"admrul": 7, "ordin": 7, "licbyl": 7, "admbyl": 7, "ordinbyl": 14}
KEEP_RATIO = 0.97                 # 다시 훑은 건수가 공식 건수의 이만큼이 안 되면 옛 목록을 지키고 더하기만 한다
_JUNK = re.compile(r"^[ㅇ○◯.\s]*$|^별지와 같다")     # 기관이 가린 자리표시만 있는 칸


def flat(value) -> str:
    """문자열·중첩 목록·{'조문내용': …} 를 한 줄 글로."""
    if isinstance(value, dict):
        value = list(value.values())
    if isinstance(value, list):
        return " ".join(filter(None, map(flat, value)))
    text = re.sub(r"<[^>]*>", " ", html.unescape(str(value or "")))
    return re.sub(r"\s+", " ", text).strip().replace("null", "")


def day(value: str) -> str:
    """'2026.12.9.' · '20261209' → '2026.12.09'"""
    m = re.match(r"\s*(\d{4})\D?\s*(\d{1,2})\D?\s*(\d{1,2})", str(value or ""))
    return f"{m[1]}.{int(m[2]):02d}.{int(m[3]):02d}" if m and m[1] > "1900" else ""


def form_row(row: dict) -> tuple[str, list[str]]:
    """별표·서식. 제목 앞의 '[별지 제10호서식]' 은 번호 칸으로 옮긴다."""
    title = flat(row.get("별표명")).strip('" ')
    kind, digits = flat(row.get("별표종류")) or "별표", re.sub(r"\D", "", str(row.get("별표번호") or ""))
    no = f"{kind} {int(digits[:4])}" + (f"의{int(digits[4:])}" if int(digits[4:] or 0) else "") if digits and int(digits[:4]) else kind
    m = re.match(r"(?:\[([^\]]{1,30})\]|[(<]((?:별지|별표|서식)[^)>]{0,20})[)>])\s*(.*)", title)
    if m:
        no, title = m[1] or m[2], m[3]
    parent = flat(row.get("관련법령명") or row.get("관련행정규칙명") or row.get("관련자치법규명"))
    file = re.search(r"flSeq=(\d+)", str(row.get("별표서식파일링크") or row.get("별표서식PDF파일링크") or ""))
    if re.fullmatch(r"(별표|별지|서식)?\s*제?\d*호?(서식)?", title):       # 이름이 비었거나 번호뿐이면 딸린 법령 이름으로
        title = f"{parent} {no}"
    return str(row.get("별표일련번호") or ""), [title[:200], no[:40], day(row.get("공포일자") or row.get("발령일자")),
            (flat(row.get("전체기관명")) or flat(row.get("소관부처명")))[:60], file[1] if file else "", parent[:120]]


def list_row(target: str, row: dict) -> tuple[str, list[str]]:
    if TARGETS[target][0] == "form":
        return form_row(row)
    _, org, _, title, no, date, _ = TARGETS[target]
    seq = next((str(v) for k, v in row.items() if k.endswith("일련번호") and v), "")
    name = re.sub(r"^[○◯ㅇ\s]+(?=\S)", "", flat(row.get(title))) or flat(row.get(title))
    number = flat(row.get(no)) if no else ""
    when = day(row.get(date)) if date else ""
    if not when:                                   # 날짜를 주지 않는 위원회는 의결번호의 연도만 쓴다
        m = re.search(r"제\s*((?:19|20)\d{2})\s*-", number)
        when = m[1] if m else ""
    if target == "admrul":
        org = flat(row.get("소관부처명"))
        number = " ".join(filter(None, (flat(row.get("행정규칙종류")), f"제{number}호" if number else "")))
    if target == "kmstSpecialDecc":
        org = flat(row.get("재결청")) or org
    rec = [name[:300], number[:80], when, org[:60]]
    if target == "ordin":
        rec[1] = " ".join(filter(None, (flat(row.get("자치법규종류")), f"제{number}호" if number else "")))
        rec[3] = flat(row.get("지자체기관명"))[:60]
        rec += [str(row.get("자치법규ID") or ""), "현행"]
    if target == "admrul":
        rec += [str(row.get("행정규칙ID") or ""), str(row.get("현행연혁구분") or "")]
    return seq, rec


def text_of(target: str, payload: dict) -> str | None:
    """요지 앞부분. 공식 API 가 '없다'고 답한 것은 ""."""
    body = next(iter(payload.values()), None) if isinstance(payload, dict) else None
    if isinstance(body, str):
        return "" if "일치하는" in body else None
    if not isinstance(body, dict):
        return None
    if isinstance(body.get("의결서"), dict):
        body = body["의결서"]
    if target == "admrul":
        body = body.get("조문") if isinstance(body.get("조문"), dict) else body
        body = {"조문내용": body.get("조문내용")}
    parts = [t for t in (flat(body.get(k)) for k in TARGETS[target][6]) if len(t) > 5 and not _JUNK.match(t)]
    result = flat(body.get("판정결과")) if target == "nlrc" else ""
    return " ".join(([f"판정결과: {result}."] if result else []) + parts)[:TEXT_MAX]


def load(path: Path) -> dict:
    if not path.exists():
        return {}
    with gzip.open(path, "rt", encoding="utf-8") as fh:     # 깨진 묶음을 빈 묶음으로 덮지 않게 그대로 실패한다
        return json.load(fh)


def save(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    # mtime=0: 내용이 같으면 파일도 같아 git 이력에 새로 쌓이지 않는다
    tmp.write_bytes(gzip.compress(json.dumps(dict(sorted(data.items())), ensure_ascii=False, separators=(",", ":")).encode(), mtime=0))
    tmp.replace(path)


def add_rows(folder: Path, rows: list[tuple[str, list[str]]], sub: str = "list") -> int:
    """목록을 연도 묶음에 넣고 새로 들어온 건수를 돌려준다."""
    by: dict[str, dict] = {}
    for seq, rec in rows:
        if seq:
            by.setdefault(rec[2][:4] or "0000", {})[seq] = rec
    fresh = 0
    for year, part in by.items():
        path = folder / sub / f"{year}.json.gz"
        old = load(path)
        fresh += sum(1 for s in part if s not in old)
        if any(old.get(s) != r for s, r in part.items()):
            save(path, {**old, **part})
    return fresh


def fetch_page(api: Api, target: str, page: int) -> tuple[int, list]:
    data = api.get("lawSearch", target=target, display=PAGE, page=page, sort="ddes")
    body = next((v for v in data.values() if isinstance(v, dict)), {})
    if "totalCnt" not in body:
        raise Unreachable("목록 형식 오류")
    # 자료 칸 이름은 대개 대상 이름이지만 자치법규는 'law' 다
    rows = next((v for v in body.values() if isinstance(v, (list, dict)) and v), None) or []
    if not rows and (page - 1) * PAGE < int(body["totalCnt"]):
        raise Unreachable(f"{page}쪽이 비어 있음")      # 빈 쪽을 '자료 없음'으로 넘기지 않는다
    return int(body["totalCnt"]), [list_row(target, r) for r in ([rows] if isinstance(rows, dict) else rows)]


def swap(folder: Path, official: int) -> None:
    """다시 훑은 목록으로 바꾼다. 덜 받았으면 옛 목록에 더하기만 한다."""
    rows = {s: r for p in (folder / "next").glob("*.json.gz") for s, r in load(p).items()}
    if len(rows) >= official * KEEP_RATIO:
        shutil.rmtree(folder / "list", ignore_errors=True)
        (folder / "next").rename(folder / "list")
    else:
        warn(f"{folder.name}: 다시 훑은 목록이 {official}건 중 {len(rows)}건이라 옛 목록을 지킵니다")
        add_rows(folder, list(rows.items()))
        shutil.rmtree(folder / "next", ignore_errors=True)


def collect_list(api: Api, pool: ThreadPoolExecutor, folder: Path, target: str, st: dict, step: int,
                 checkpoint=lambda: None) -> int:
    """처음에는 끝까지, 그 뒤에는 새 자료가 없는 묶음이 나올 때까지만 앞쪽을 훑는다. RESCAN_DAYS 마다 처음부터 다시."""
    limit = RESCAN_DAYS.get(target)
    if limit and st.get("complete") and (datetime.now(KST) - datetime.fromisoformat(st["complete"])).days >= limit:
        st.pop("complete")
        st.update(page=1, rescan=True)
        shutil.rmtree(folder / "next", ignore_errors=True)
    page, fresh = (1 if st.get("complete") else st.get("page", 1)), 0
    while True:
        got = list(pool.map(lambda p: fetch_page(api, target, p), range(page, page + step)))
        total = max(t for t, _ in got)
        new = add_rows(folder, [r for _, rows in got for r in rows], "next" if st.get("rescan") else "list")
        fresh += new
        page += step
        st["official"] = total
        if not st.get("complete"):
            st["page"] = page
        checkpoint()                   # 작업이 강제로 끊겨도 받은 쪽부터 잇는다
        if (page - 1) * PAGE >= total:
            if st.pop("rescan", None):
                swap(folder, total)
            st.setdefault("complete", now())
            return fresh
        if st.get("complete") and not new:
            return fresh


def collect_text(api: Api, pool: ThreadPoolExecutor, folder: Path, target: str) -> int:
    """요지가 없는 자료를 일련번호 묶음 단위로 채운다. 최신 묶음부터."""
    if not TARGETS[target][6]:          # 별표·서식은 파일이고, 조례 첫머리는 거의 '~을 목적으로 한다'뿐이라 받지 않는다
        return 0
    groups: dict[int, list[str]] = {}
    for path in (folder / "list").glob("*.json.gz"):
        for seq in load(path):
            groups.setdefault(int(seq) // CHUNK, []).append(seq)

    links = load(folder / "links.json.gz")

    def one(seq: str):
        try:
            if target in DOC_LINK and seq not in links:
                m = re.search(r"decsnDocDatSeq=(\d+)", api.page("lawService", target=target, ID=seq))
                if not m:
                    return seq, None
                links[seq] = m[1]
            return seq, text_of(target, api.get("lawService", target=target, ID=seq))
        except Unreachable:
            return seq, None
        except Stop as exc:
            return seq, exc

    added = 0
    for no in sorted(groups, reverse=True):
        path = folder / "text" / f"{no}.json.gz"
        have = load(path)
        todo = sorted((s for s in set(groups[no]) if s not in have), key=int, reverse=True)
        if not todo:
            continue
        got = list(pool.map(one, todo))
        new = {s: t for s, t in got if isinstance(t, str)}
        if new:
            save(path, {**have, **new})
            added += len(new)
        if links:
            save(folder / "links.json.gz", links)
        halted = next((t for _, t in got if isinstance(t, Stop)), None)
        if halted:
            halted.added = added
            raise halted
    return added


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("root")
    ap.add_argument("--deadline-minutes", type=float, default=35)
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--lists-only", action="store_true", help="목록만 받는다")
    ap.add_argument("--only", default="", help="쉼표로 나눈 대상 이름(시험용)")
    args = ap.parse_args()
    out = Path(args.root) / "legal" / "v1" / "extra"
    out.mkdir(parents=True, exist_ok=True)
    state_path = out / "state.json"
    state = json.loads(state_path.read_text(encoding="utf-8")) if state_path.exists() else {}

    def checkpoint() -> None:
        state_path.write_text(json.dumps(state, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")

    api = Api(time.monotonic() + args.deadline_minutes * 60, args.workers)
    names = [t for t in TARGETS if not args.only or t in args.only.split(",")]
    run: dict = {"at": now(), "list": {}, "text": {}, "stopped": ""}
    with ThreadPoolExecutor(args.workers) as pool:
        def work() -> None:
            for t in names:
                try:
                    run["list"][t] = run["list"].get(t, 0) + collect_list(api, pool, out / t, t, state.setdefault(t, {}), args.workers, checkpoint)
                except Unreachable as exc:
                    warn(f"{t} 목록 접속 실패({exc}) — 다음 실행에서 이어 받습니다")
            for t in [] if args.lists_only else sorted(names, key=lambda n: state[n].get("official", 0)):      # 적은 것부터 끝낸다
                try:
                    run["text"][t] = run["text"].get(t, 0) + collect_text(api, pool, out / t, t)
                except Stop as exc:
                    run["text"][t] = run["text"].get(t, 0) + getattr(exc, "added", 0)
                    raise

        run["stopped"] = patient(api, work)
    for t in names:                                  # 건수는 파일을 다시 세어 적는다
        folder = out / t
        listed = {s for p in (folder / "list").glob("*.json.gz") for s in load(p)}
        texts = [v for p in (folder / "text").glob("*.json.gz") for v in load(p).values()]
        state.setdefault(t, {}).update(listed=len(listed), checked=len(texts), with_text=sum(1 for v in texts if v))
    run["calls"] = api.calls
    state["last_run"] = run
    checkpoint()
    if run["stopped"]:
        warn(f"중간에 멈춤: {run['stopped']}. 다음 실행에서 이어 받습니다")
    print(json.dumps(state, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
