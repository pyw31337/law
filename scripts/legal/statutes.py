#!/usr/bin/env python3
"""scripts/legal/statutes.py — 현행 법령 전체(법률·시행령·시행규칙 등)의 조문을 legal 브랜치에 법령별 파일로 보관한다.

  python scripts/legal/statutes.py <legal 체크아웃> [--deadline-minutes 5] [--workers 6] [--rescan] [--accept 법령ID]

설계: docs/STATUTE_EXPANSION.md
1) 법령마다 검색하지 않고 공식 현행 목록 전체를 하루 한 번 훑어 일련번호(MST)·시행일을 비교한다.
2) 바뀐 법령만 본문을 받는다(핵심 법령 → 법률 → 시행령 → 나머지 순, 여러 건을 동시에). 목록 훑기와 대기열은 index.json 에 남아, 끊겨도 다음 실행이 잇는다.
3) 접속 실패는 '자료 없음'으로 적지 않는다. 조문이 없거나 30% 넘게 줄면 직전 파일을 지킨다.
4) 시행 예정 개정은 upcoming 에만 적고 현행 조문을 덮지 않는다.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import threading
import time
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import law_names  # noqa: E402
from collect_statutes_articles import FORMAT, HEADERS, clean, compose_article  # noqa: E402

KST = timezone(timedelta(hours=9))
BASE = "http://www.law.go.kr/DRF"      # collect.py 와 같은 주소
PAGE = 100
SHRINK = 0.7                           # 직전 조문 수의 70% 미만이면 저장하지 않는다
EMPTY_RETRY_DAYS = 14                  # 조문이 없는 법령(서식뿐인 규칙 등)은 개정되거나 이만큼 지나면 다시 본다
FAIL_LIMIT = 4                         # 연속 접속 실패가 이만큼이면 이번 실행을 접는다


class Unreachable(Exception):
    """접속 실패(자료가 없다는 뜻이 아니다)."""


class Stop(Exception):
    """시간 예산 소진 또는 연속 접속 실패."""


class Outage(Stop):
    """연속 접속 실패. GitHub 러너에서 국내 기관 접속이 통째로 끊기는 때가 있어 기다렸다 다시 해 본다."""


OUTAGE_WAIT = 180


def patient(api: "Api", work) -> str:
    """work() 를 끝까지 한다. 접속이 끊기면 시간이 남아 있는 동안 기다렸다 이어서 한다. 멈춘 까닭을 돌려준다."""
    while True:
        try:
            work()
            return ""
        except Outage as exc:
            if time.monotonic() + OUTAGE_WAIT + 60 > api.deadline:
                return str(exc)
            warn(f"{exc} — {OUTAGE_WAIT}초 뒤 다시 시도합니다")
            time.sleep(OUTAGE_WAIT)
            api.streak = 0
        except Stop as exc:
            return str(exc)


def warn(msg: str) -> None:
    print(f"::warning::{msg}")


class Api:
    def __init__(self, deadline: float, workers: int = 1) -> None:
        # 비밀값이 이메일 전체로 들어 있어도 아이디 부분만 쓴다(collect.py 와 같음)
        self.oc = (os.environ.get("LAW_OC") or "pyw31337").strip().split("@")[0]
        self.deadline = deadline
        # 여러 건을 동시에 받으면 잠깐 끊긴 한 번에 모두 실패한다. 동시 수만큼 늘려 '연속 실패'의 뜻을 유지한다
        self.fail_limit = FAIL_LIMIT * max(1, workers)
        self.streak = 0
        self.calls = 0
        self.lock = threading.Lock()

    def get(self, service: str, **params) -> dict:
        return self._call(service, {"type": "JSON", **params}, json.loads)

    def page(self, service: str, **params) -> str:
        return self._call(service, {"type": "HTML", **params}, str)

    def _call(self, service: str, params: dict, read):
        url = f"{BASE}/{service}.do?" + urllib.parse.urlencode({"OC": self.oc, **params})
        for attempt in range(4):
            if time.monotonic() > self.deadline:
                raise Stop("시간 예산 소진")
            with self.lock:
                self.calls += 1
            try:
                with urllib.request.urlopen(urllib.request.Request(url, headers=HEADERS), timeout=20) as r:
                    data = read(r.read().decode("utf-8", "replace"))
                self.streak = 0
                return data
            except (OSError, ValueError) as exc:
                last = type(exc).__name__   # 주소에 OC 가 있어 예외 전문은 출력하지 않는다
                time.sleep(1 + 3 * attempt)
        with self.lock:
            self.streak += 1
        if self.streak >= self.fail_limit:
            raise Outage(f"연속 접속 실패 {self.streak}회({last})")
        raise Unreachable(last)


def now() -> str:
    return datetime.now(KST).isoformat(timespec="seconds")


def dump(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")
    tmp.replace(path)


def list_page(api: Api, page: int, **params) -> tuple[int, list[dict]]:
    body = api.get("lawSearch", target="law", display=PAGE, page=page, **params).get("LawSearch")
    if not isinstance(body, dict) or "totalCnt" not in body:
        raise Unreachable("목록 형식 오류")   # 키 오류·점검 안내를 '0건'으로 읽지 않는다
    rows = body.get("law") or []
    return int(body["totalCnt"]), [rows] if isinstance(rows, dict) else rows


def entry(row: dict) -> dict:
    return {"name": clean(row.get("법령명한글")), "type": str(row.get("법령구분명") or ""),
            "ministry": clean(row.get("소관부처명"), 60), "mst": str(row.get("법령일련번호") or ""),
            "promulgated": str(row.get("공포일자") or ""), "enforced": str(row.get("시행일자") or "")}


def scan(api: Api, index: dict, rescan: bool = False) -> None:
    """현행 목록 전체를 훑어 모든 법령의 최신 MST·시행일과 공식 건수를 적는다."""
    today = now()[:10]
    official = index.get("official", {})
    listed = sum(1 for h in index["laws"].values() if h.get("want"))
    # 오늘 훑었어도 목록이 색인에 다 들어 있지 않으면(핵심 법령만 적던 이전 판) 다시 훑는다
    if official.get("scanned_at", "")[:10] == today and listed >= official.get("total", 0) * 0.99 and not rescan:
        return
    part = index.get("scan") or {}
    if part.get("day") != today or rescan:
        part = {"day": today, "page": 1, "seen": 0, "by_type": {}, "hits": {}}
    index["scan"] = part
    known_ids = set(index["laws"])
    while True:
        total, rows = list_page(api, part["page"])
        if not rows:
            break
        for row in rows:
            part["seen"] += 1
            kind = str(row.get("법령구분명") or "기타")
            part["by_type"][kind] = part["by_type"].get(kind, 0) + 1
            law_id = str(row.get("법령ID") or "")
            if law_id:
                part["hits"][law_id] = entry(row)
        part["page"] += 1
        if (part["page"] - 1) * PAGE >= total:
            break
    if part["seen"] < total * 0.99:
        raise Unreachable(f"목록이 {total}건 중 {part['seen']}건에서 끝남")
    hits = part["hits"]
    index["official"] = {"scanned_at": now(), "total": total,
                         "by_type": dict(sorted(part["by_type"].items(), key=lambda x: -x[1]))}
    for law_id, want in hits.items():
        index["laws"].setdefault(law_id, {})["want"] = want
    found = {law_names.key(w["name"]) for w in hits.values()}
    index["missing"] = [n for n in law_names.CORE if law_names.key(n) not in found]
    index["gone"] = sorted(known_ids - set(hits))        # 현행 목록에서 사라짐(폐지 등). 파일은 지우지 않는다
    index.pop("scan")


def scan_upcoming(api: Api, index: dict) -> None:
    """공포됐지만 아직 시행 전인 개정(nw=2)."""
    if index.get("upcoming_at", "")[:10] == now()[:10]:
        return
    found: dict[str, list] = {}
    page, total = 1, 1
    while (page - 1) * PAGE < total:
        total, rows = list_page(api, page, nw=2)
        for row in rows:
            law_id = str(row.get("법령ID") or "")
            if law_id in index["laws"]:
                e = entry(row)
                found.setdefault(law_id, []).append(
                    {"enforced": e["enforced"], "promulgated": e["promulgated"], "mst": e["mst"]})
        page += 1
    index["upcoming"] = {k: sorted(v, key=lambda x: x["enforced"]) for k, v in sorted(found.items())}
    index["upcoming_at"] = now()


def is_current(have: dict) -> bool:
    want = have.get("want") or {}
    return (have.get("mst"), have.get("enforced"), have.get("fmt")) == (want.get("mst"), want.get("enforced"), FORMAT)


def resting(have: dict) -> bool:
    """한 번도 받은 적 없고 본문에 조문이 없던 법령은 같은 판본인 동안 매번 다시 묻지 않는다."""
    empty = have.get("empty") or {}
    if have.get("mst") or empty.get("mst") != have["want"].get("mst"):
        return False
    return (datetime.now(KST) - datetime.fromisoformat(empty["at"])).days < EMPTY_RETRY_DAYS


def queue(index: dict, core: dict[str, int]) -> list[str]:
    """이미 보관 중인데 개정된 법령 먼저, 그다음 인용이 많은 순, 법률 → 시행령 → 나머지."""
    todo = [i for i, h in index["laws"].items() if h.get("want") and not is_current(h) and not resting(h)]
    kinds = {"헌법": 0, "법률": 1, "대통령령": 2}
    return sorted(todo, key=lambda i: (not index["laws"][i].get("mst"),
                                       core.get(law_names.key(index["laws"][i]["want"]["name"]), 999),
                                       kinds.get(index["laws"][i]["want"].get("type"), 3)))


def parse(detail: dict) -> tuple[dict, list[list[str]]]:
    law = detail.get("법령") or {}
    units = (law.get("조문") or {}).get("조문단위") or []
    arts = []
    for u in [units] if isinstance(units, dict) else units:
        no = str(u.get("조문번호") or "").strip()
        if u.get("조문여부") != "조문" or not no.isdigit():
            continue                        # '전문'은 편·장·절 제목
        sub = str(u.get("조문가지번호") or "").strip()
        title, text = compose_article(u)
        if text:
            arts.append([f"제{no}조" + (f"의{sub}" if sub else ""), title, text])
    return law.get("기본정보") or {}, arts


def fetch(api: Api, out: Path, index: dict, law_id: str, accept: bool = False) -> str:
    have = index["laws"][law_id]
    want = have["want"]
    # target=law 는 efYd 를 무시하고, 나눠 시행되는 개정에서 아직 시행 전인 조문을 준다(건축법·주택법 실측)
    basic, arts = parse(api.get("lawService", target="eflaw", MST=want["mst"], efYd=want["enforced"]))
    problem = ""
    if not arts:
        problem = "조문 0개"
    elif str(basic.get("법령ID") or law_id) != law_id:
        problem = f"다른 법령({basic.get('법령ID')})이 옴"
    elif str(basic.get("시행일자") or "") != want["enforced"]:
        problem = f"시행일 불일치(목록 {want['enforced']}, 본문 {basic.get('시행일자')})"
    elif have.get("articles") and len(arts) < have["articles"] * SHRINK and not accept:
        problem = f"조문이 {have['articles']}개에서 {len(arts)}개로 줄어듦"
    if problem:
        have["problem"] = problem
        if not have.get("mst") and not arts:
            have["empty"] = {"mst": want["mst"], "at": now()}
            return "empty"
        warn(f"{want['name']}: {problem} — 직전 자료를 유지합니다")
        return "rejected"
    path = out / f"{law_id}.json"
    dump(path, {"schema": "letslaw.statute.v1", "id": law_id, **want, "fetched_at": now(),
                "count": len(arts), "articles": arts})
    index["laws"][law_id] = {**want, "articles": len(arts), "bytes": path.stat().st_size,
                             "fmt": FORMAT, "fetched_at": now(), "want": want}
    return "ok"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("root")
    ap.add_argument("--deadline-minutes", type=float, default=5)
    ap.add_argument("--workers", type=int, default=6, help="동시에 받는 법령 수")
    ap.add_argument("--rescan", action="store_true", help="오늘 이미 훑었어도 목록을 다시 훑는다")
    ap.add_argument("--accept", default="", help="조문이 크게 줄어든 개정을 확인했을 때 받아들일 법령ID")
    args = ap.parse_args()
    out = Path(args.root) / "legal" / "v1" / "statutes"
    out.mkdir(parents=True, exist_ok=True)
    path = out / "index.json"
    # 깨진 색인을 빈 색인으로 덮지 않는다: 읽지 못하면 그대로 실패한다
    index = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    index.setdefault("schema", "letslaw.statutes.index.v1")
    index.setdefault("laws", {})
    core = {law_names.key(n): i for i, n in enumerate(law_names.CORE)}
    api = Api(time.monotonic() + args.deadline_minutes * 60, args.workers)
    done = {"ok": 0, "rejected": 0, "empty": 0, "unreachable": 0}
    note = ""

    def one(law_id: str):
        try:
            return fetch(api, out, index, law_id, law_id == args.accept)
        except Unreachable:
            return "unreachable"
        except Stop as exc:
            return exc

    def work() -> None:
        nonlocal note
        note = ""
        for step in (lambda: scan(api, index, args.rescan), lambda: scan_upcoming(api, index)):
            try:
                step()
            except Unreachable as exc:
                note = f"목록 접속 실패({exc})"
        todo = queue(index, core)
        if note and not todo:              # 목록을 다 못 훑어 받을 것이 없으면, 남은 시간에 기다렸다 그 쪽부터 잇는다
            raise Outage(note)
        with ThreadPoolExecutor(max(1, args.workers)) as pool:
            for at in range(0, len(todo), 60):       # 60건씩 끊어 받고, 중간에 끊겨도 잃지 않게 색인을 저장한다
                results = list(pool.map(one, todo[at:at + 60]))
                for r in results:
                    if isinstance(r, str):
                        done[r] += 1
                dump(path, index)
                halted = next((r for r in results if isinstance(r, Stop)), None)
                if halted:
                    raise halted

    stopped = patient(api, work) or note
    index["laws"] = dict(sorted(index["laws"].items()))
    pending = queue(index, core)
    index["updated"] = now()
    index["last_run"] = {**done, "pending": len(pending), "calls": api.calls, "stopped": stopped}
    dump(path, index)
    if stopped:
        warn(f"법령 수집이 중간에 멈춤: {stopped}. 다음 실행에서 이어 받습니다")
    if index.get("missing"):
        warn("공식 현행 목록에 없는 이름: " + ", ".join(index["missing"]))
    if index.get("gone"):
        warn("현행 목록에서 사라진 법령: " + ", ".join(index["laws"][i].get("name", i) for i in index["gone"]))
    print(json.dumps({"official": index.get("official"), "stored": sum(1 for h in index["laws"].values() if h.get("mst")),
                      **index["last_run"]}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
