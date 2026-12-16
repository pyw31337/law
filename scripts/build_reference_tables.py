#!/usr/bin/env python3
"""역대 장관 재임 기간 표 생성기.

원천: 위키데이터(SPARQL) 각 부처 장관 직위(P39)의 재임 기간. 수집 결과를
`scripts/reference/ministers_wikidata_raw.json` 에 그대로 보관하고, 이 스크립트가
부처별 표(`scripts/reference/ministers.json`)로 정리한다.

원칙:
  - 위키데이터에 기록이 없는 기간은 비워 둔다(추정 금지). 화면에서는 '확인 불가'로 표시.
  - 재임 종료일이 비어 있는 항목은 '기록 미갱신'으로 표시하고 그대로 쓴다.
  - 이름이 1글자로 잘린 기록은 버린다(데이터 결함).

사용: python3 scripts/build_reference_tables.py
"""
from __future__ import annotations

import json
from pathlib import Path

REF = Path(__file__).resolve().parent / "reference"

POSITIONS = {
    "Q12592410": "국토교통부",
    "Q12592471": "기획재정부",
    "Q12592448": "법무부",
    "Q12592441": "과학기술정보통신부",
    "Q12592509": "외교부",
    "Q12592496": "행정안전부",
    "Q12592439": "문화체육관광부",
    "Q16176751": "보건복지부",
    "Q12592375": "고용노동부",
    "Q16176893": "산업통상자원부",
    "Q12592405": "국방부",
    "Q16176423": "농림축산식품부",
}


def main() -> None:
    raw = json.loads((REF / "ministers_wikidata_raw.json").read_text(encoding="utf-8"))
    table: dict[str, list] = {}
    for binding in raw["results"]["bindings"]:
        qid = binding["pos"]["value"].rsplit("/", 1)[-1]
        ministry = POSITIONS.get(qid)
        if not ministry:
            continue
        name = binding["personLabel"]["value"].strip()
        if len(name) < 2:
            continue
        start = binding["start"]["value"][:10]
        end = (binding.get("end") or {}).get("value", "")[:10]
        table.setdefault(ministry, []).append({"name": name, "start": start, "end": end,
                                               "source": "wikidata", "position_qid": qid})
    for ministry, rows in table.items():
        rows.sort(key=lambda r: r["start"])
    doc = {
        "schema": "letslaw.ministers.v1",
        "generated_at": "2026-12-17",
        "source": "Wikidata (P39 재임 기간). https://www.wikidata.org — SPARQL 결과 원본은 ministers_wikidata_raw.json",
        "note": ("부처 장관 재임 기간 표. 위키데이터에 기록이 없는 기간은 비어 있으며, "
                 "원장은 그런 법안에 '장관 확인 불가'를 표시한다(추정 금지)."),
        "coverage": sorted(table),
        "ministries": table,
    }
    (REF / "ministers.json").write_text(json.dumps(doc, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps({k: len(v) for k, v in sorted(table.items())}, ensure_ascii=False, indent=1))
    print("total", sum(len(v) for v in table.values()))


if __name__ == "__main__":
    main()
