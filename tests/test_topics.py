#!/usr/bin/env python3
"""상황 안내가 가리키는 조문·제목·숫자가 저장된 현행 법령과 맞는지 확인한다."""
import json
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import build_content  # noqa: E402

DOC = json.loads((ROOT / "data/topics.json").read_text(encoding="utf-8"))
TOPICS = DOC["topics"]
LAWS = {r[1]: r[0] for r in json.loads((ROOT / "data/archive/statutes.json").read_text(encoding="utf-8"))}
squash = lambda s: re.sub(r"\s", "", s)  # noqa: E731


def article(law, art, cache={}):  # noqa: B006
    if law not in cache:
        data = json.loads((ROOT / "data/archive/law" / f"{LAWS[law]}.json").read_text(encoding="utf-8"))
        cache[law] = {a[0]: a for a in data["articles"]}
    return cache[law].get(art)


class Topics(unittest.TestCase):
    def test_statutes_exist_with_same_title(self):
        for t in TOPICS:
            for s in t["statutes"]:
                with self.subTest(topic=t["id"], art=s["art"]):
                    a = article(s["law"], s["art"])
                    self.assertIsNotNone(a)
                    self.assertEqual(squash(a[1]).strip("()"), squash(s["title"]))

    def test_fact_numbers_are_in_the_article(self):
        """큰 숫자로 보여 주는 기한·금액은 근거 조문에 그 숫자가 있어야 한다(개정되면 여기서 멈춘다)."""
        known = {("deposit", "익일 0시"), ("deposit", "5%"), ("inheritance", "1.5 : 1")}   # 조문은 '다음 날', '20분의 1', '5할 가산'으로 적는다
        for t in TOPICS:
            for f in t["facts"]:
                m = re.match(r"^(.+?)\s*(제\d+조(?:의\d+)?)$", f["basis"])
                if not m or m.group(1) not in LAWS or (t["id"], f["n"]) in known:
                    continue
                with self.subTest(topic=t["id"], fact=f["n"]):
                    a = article(m.group(1), m.group(2))
                    self.assertIsNotNone(a)
                    for n in re.findall(r"\d+(?:\.\d+)?", f["n"]):
                        self.assertIn(n, squash(a[2]))

    def test_links_between_topics(self):
        ids = [t["id"] for t in TOPICS]
        self.assertEqual(len(ids), len(set(ids)))
        terms = json.loads((ROOT / "data/search_terms.json").read_text(encoding="utf-8"))
        self.assertEqual({r[0] for r in terms["topics"]}, set(ids))      # 모든 상황이 검색에서 연결된다
        self.assertLessEqual(set(ids), set(build_content.CORE))
        icons = (ROOT / "js/law-common.js").read_text(encoding="utf-8")
        for t in TOPICS:
            self.assertLessEqual(set(t["related"]), set(ids) - {t["id"]})
            self.assertRegex(icons, rf"(?m)^    '?{re.escape(t['icon'])}'?: '<")
            self.assertTrue(t["group"])
            self.assertEqual(len(t["steps"]), 4)

    def test_case_topic_ids(self):
        js = (ROOT / "js/case-analysis.js").read_text(encoding="utf-8")
        ids = {t["id"] for t in TOPICS}
        used = re.findall(r"\['([a-z-]+)', '[가-힣]", js[js.index("CRIME_TOPIC"):js.index("function nextActionsHTML")])
        self.assertGreater(len(used), 10)
        self.assertLessEqual(set(used), ids)


if __name__ == "__main__":
    unittest.main()
