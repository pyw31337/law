import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


class Hero(unittest.TestCase):
    def test_home_hero_wired_to_daily_feed(self):
        html = (ROOT / "index.html").read_text()
        for needle in ('id="hero"', 'id="heroTabs"', 'id="heroSrc"', "css/hero.css", "js/hero.js"):
            self.assertIn(needle, html)
        # 출처는 접힌 영역에만 둔다.
        self.assertIn('<details class="hero-src">', html)
        js = (ROOT / "js/hero.js").read_text()
        self.assertIn("data/linked_feeds.json", js)
        self.assertIn("data/legal_concepts.json", js)

    def test_feed_has_slidable_items_with_concepts(self):
        feed = json.loads((ROOT / "data/linked_feeds.json").read_text())
        raw = json.loads((ROOT / "data/legal_concepts.json").read_text())
        concepts = {c["id"]: c for c in raw["concepts"]}
        items = [
            x for x in feed["news"]["items"]
            if x.get("title") and x.get("url") and x.get("image") and x.get("date")
            and any(c in concepts for c in x.get("concepts") or [])
        ]
        self.assertGreaterEqual(len(items), 2)
        for x in items:
            for c in x["concepts"]:
                if c in concepts:
                    self.assertTrue(concepts[c]["name"])
                    self.assertTrue(concepts[c]["plain"])


if __name__ == "__main__":
    unittest.main()
