#!/usr/bin/env python3
"""scripts/check_topics.py — 상황 안내(data/topics.json)의 조문·제목·숫자를 저장된 현행 법령과 대조한다.

법이 개정돼 안내가 낡으면 목록으로 알려 준다. 수집을 멈추지 않도록 테스트가 아니라
품질 지표(record_observability.py)에서 매일 센다.  직접 보기: python3 scripts/check_topics.py
"""
from __future__ import annotations

import json
import re
from pathlib import Path

DATA = Path(__file__).resolve().parents[1] / "data"
# 조문이 숫자를 다른 말로 적은 것: '다음 날', '20분의 1', '5할을 가산'
SAME_MEANING = {("deposit", "익일 0시"), ("deposit", "5%"), ("inheritance", "1.5 : 1")}


def squash(text: str) -> str:
    return re.sub(r"\s", "", text or "")


def mismatches(data: Path = DATA) -> list[str]:
    topics = json.loads((data / "topics.json").read_text(encoding="utf-8"))["topics"]
    ids = {r[1]: r[0] for r in json.loads((data / "archive" / "statutes.json").read_text(encoding="utf-8"))}
    cache: dict[str, dict] = {}

    def article(law: str, art: str):
        if law not in ids:
            return None
        if law not in cache:
            doc = json.loads((data / "archive" / "law" / f"{ids[law]}.json").read_text(encoding="utf-8"))
            cache[law] = {a[0]: a for a in doc["articles"]}
        return cache[law].get(art)

    out = []
    for t in topics:
        for s in t["statutes"]:
            a = article(s["law"], s["art"])
            if not a:
                out.append(f"{t['name']}: {s['law']} {s['art']} 없음")
            elif squash(a[1]).strip("()") != squash(s["title"]):
                out.append(f"{t['name']}: {s['law']} {s['art']} 제목이 '{a[1]}'(으)로 바뀜")
        for f in t["facts"]:
            m = re.match(r"^(.+?)\s*(제\d+조(?:의\d+)?)$", f["basis"])
            if not m or m.group(1) not in ids or (t["id"], f["n"]) in SAME_MEANING:
                continue
            a = article(m.group(1), m.group(2))
            if not a or any(n not in squash(a[2]) for n in re.findall(r"\d+(?:\.\d+)?", f["n"])):
                out.append(f"{t['name']}: '{f['n']}'이(가) {f['basis']}에 없음")
    return out


if __name__ == "__main__":
    found = mismatches()
    print("\n".join(found) or "상황 안내가 현행 조문과 모두 맞습니다")
