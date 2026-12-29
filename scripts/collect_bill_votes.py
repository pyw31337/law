#!/usr/bin/env python3
"""의안별 본회의 표결현황 수집기 (열린국회정보 ncocpgfiaoituanbr).

collect_laws_ledger 의 DB(bills)에 vote_total/vote_yes/vote_no/vote_abs/member_tcnt 를 채운다.
기존 값을 지우지 않고, 표결현황에 있는 의안만 갱신한다.
"""
import argparse
import json

from collect_laws_ledger import api, clean, db

SVC = "ncocpgfiaoituanbr"  # 의안별 표결현황


def num(value):
    text = clean(value).replace(",", "")
    return int(text) if text.isdigit() else None


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--ages", default="22")
    args = ap.parse_args()
    ages = []
    for part in args.ages.split(","):
        if "-" in part:
            a, b = part.split("-")
            ages += list(range(int(a), int(b) + 1))
        else:
            ages.append(int(part))
    conn = db()
    updated = 0
    seen = 0
    for age in ages:
        page_no = 1
        while True:
            total, rows = api(SVC, {"AGE": age, "pIndex": page_no, "pSize": 1000})
            if not rows:
                break
            for row in rows:
                seen += 1
                cur = conn.execute(
                    "UPDATE bills SET vote_total=?, vote_yes=?, vote_no=?, vote_abs=?, member_tcnt=? WHERE bill_id=?",
                    (num(row.get("VOTE_TCNT")), num(row.get("YES_TCNT")), num(row.get("NO_TCNT")),
                     num(row.get("BLANK_TCNT")), num(row.get("MEMBER_TCNT")), clean(row.get("BILL_ID"))),
                )
                updated += cur.rowcount
            if page_no * 1000 >= total:
                break
            page_no += 1
    conn.commit()
    print(json.dumps({"ages": ages, "seen": seen, "updated": updated}, ensure_ascii=False))


if __name__ == "__main__":
    main()
