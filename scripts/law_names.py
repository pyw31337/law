#!/usr/bin/env python3
"""scripts/law_names.py — 법령 이름 매칭을 한 곳에서 한다.

판결문은 같은 법을 '특가법', '특정범죄가중처벌등에관한법', '구 의료법' 처럼 여러 모양으로 쓴다.
별칭은 scripts/reference/law_alias.json 하나에만 둔다. 모르는 이름은 추측하지 않고 연결하지 않는다.
"""
from __future__ import annotations

import json
import re
import unicodedata
from pathlib import Path

REF = Path(__file__).resolve().parent / "reference"
_ALIAS = json.loads((REF / "law_alias.json").read_text(encoding="utf-8"))
ABBR: dict[str, str] = _ALIAS["abbr"]
RENAMED: dict[str, str] = _ALIAS["renamed"]
_CORE = json.loads((REF / "core_laws.json").read_text(encoding="utf-8"))
CORE: list[str] = _CORE["core"]


def key(name: str) -> str:
    """비교용 이름: 띄어쓰기와 가운뎃점 표기 차이를 없앤다."""
    s = unicodedata.normalize("NFKC", name or "")
    return re.sub(r"[\s·ㆍᆞ⋅・‧•]+", "", s)


CATEGORY: dict[str, str] = {key(k): v for k, v in _CORE["category"].items()}
_CANON = {key(k): key(v) for k, v in {**ABBR, **RENAMED, "헌법": "대한민국헌법"}.items()}


def _variants(k: str):
    yield k
    if k.endswith("관한법"):
        yield k + "률"          # 판결문에서 '~에 관한 법률'의 끝 글자가 잘린 이름


def resolve(raw: str, known: dict[str, str]) -> tuple[str, bool]:
    """(법령ID, 옛 법 여부). known 은 {key(공식 이름): 법령ID}. 못 찾으면 ('', False).

    '구 의료법'은 의료법으로 잇되 옛 법으로 표시해, 화면이 현행 조문과 다를 수 있음을 알리게 한다.
    """
    k = key(raw)
    for name, old in ((k, False), (k[1:] if k.startswith("구") else "", True)):
        for v in _variants(name) if name else ():
            hit = known.get(v) or known.get(_CANON.get(v, ""))
            if hit:
                return hit, old or v in _RENAMED_KEYS
    return "", False


_RENAMED_KEYS = {key(k) for k in RENAMED}
