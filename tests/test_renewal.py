"""전면 개편(2026-12-25) 화면 계약 — 기한 근거 조문 대조 · 메뉴 · 사진 · 항소 통계."""
import json
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import build_case_analysis as bca  # noqa: E402

GUIDE = json.loads((ROOT / "data/guide.json").read_text())
PAGES = ["index", "topics", "guide", "cases", "statutes", "bills", "people", "disputes", "tools", "help"]


def node(inst, years, order, src="주문", **kw):
    return {"instance": inst, "years": years, "order": order, "src": src, "suspended": False, "life": False, **kw}


class Guide(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ids = {r[1]: r[0] for r in json.loads((ROOT / "data/archive/statutes.json").read_text())}

    def article(self, law, art):
        d = json.loads((ROOT / f"data/archive/law/{self.ids[law]}.json").read_text())
        return next((a[2] for a in d["articles"] if a[0].replace(" ", "") == art), None)

    def test_deadlines_match_statute_text(self):
        for d in GUIDE["deadlines"]:
            with self.subTest(d["name"]):
                self.assertIn(d["expect"], self.article(d["law"], d["art"]) or "")
                num = int(re.match(r"\d+", d["expect"]).group())
                want = num * 7 if d["expect"].endswith("주") else num
                self.assertEqual(d["n"], want)
                self.assertEqual(d["unit"], {"일": "d", "주": "d", "년": "y"}.get(d["expect"][-1], "m"))

    def test_tracks_point_to_real_articles_and_deadlines(self):
        dl = {d["id"] for d in GUIDE["deadlines"]}
        for t in GUIDE["tracks"]:
            self.assertEqual(len(t["steps"]), 5)
            for s in t["steps"]:
                with self.subTest(t["name"] + s["name"]):
                    self.assertTrue(self.article(s["law"], s["art"]))
                    self.assertIn(s.get("deadline", next(iter(dl))), dl)

    def test_every_topic_listed_once(self):
        ids = {t["id"] for t in json.loads((ROOT / "data/topics.json").read_text())["topics"]}
        self.assertEqual({t["id"] for t in GUIDE["topics"]}, ids)
        self.assertEqual(sorted(x for c in GUIDE["cats"] for x in c["topics"]), sorted(ids))

    def test_photos_exist(self):
        used = {x["photo"] for k in ("cats", "topics", "deadlines") for x in GUIDE[k]}
        used |= {s["photo"] for t in GUIDE["tracks"] for s in t["steps"]}
        for p in PAGES:
            used |= set(re.findall(r"img/ph/(\w+)\.webp", (ROOT / f"{p}.html").read_text()))
        for u in used:
            self.assertTrue((ROOT / f"img/ph/{u}.webp").exists() and (ROOT / f"img/ph/s/{u}.webp").exists(), u)

    def test_cc_photos_are_credited(self):
        self.assertEqual({p for c in GUIDE["credits"] for p in c["photo"]}, {"apt", "apt2", "mount"})
        for c in GUIDE["credits"]:
            self.assertTrue(c["by"] and c["license"] and c["url"].startswith("https://"))


class Pages(unittest.TestCase):
    def test_photos_named_in_scripts_exist(self):
        """화면 스크립트가 고르는 사진 이름이 실제 파일과 맞는지 본다."""
        have = {p.stem for p in (ROOT / "img/ph").glob("*.webp")}
        names = set()
        for f, pat in (("law-common", r"CAT_PICS = \{(.*?)\};"), ("bills", r"(?:RE|NAME)_PIC = (.*?);\n"), ("disputes", r"const PIC = (.*?);\n"),
                       ("case-analysis", r"(?:VIEW_PIC|PLACE) = (.*?);\n"), ("statutes", r"FEATURED = (.*?);\n"), ("tools", r"TPIC = (.*?);\n")):
            blocks = re.findall(pat, (ROOT / f"js/{f}.js").read_text(), re.S)
            self.assertTrue(blocks, f)
            for b in blocks:
                names |= set(re.findall(r"'([a-z]+\d?)'", b))
        self.assertGreater(len(names), 25)
        self.assertEqual(names - have, set())

    def test_bars_share_one_scale(self):
        """막대 높이는 비율 변수로만 정한다 — 칸에 눌려 큰 값끼리 같아 보이면 안 된다."""
        self.assertIn("* var(--h, 0)", (ROOT / "css/renew.css").read_text())
        for f in ("case-analysis", "bills"):
            self.assertNotIn('<i style="height:', (ROOT / f"js/{f}.js").read_text())

    def test_pages_share_new_style_and_menu(self):
        js = (ROOT / "js/law-common.js").read_text()
        for p in PAGES:
            html = (ROOT / f"{p}.html").read_text()
            self.assertIn("css/renew.css", html, p)
            if p != "index":
                self.assertIn(f"'{p}.html'", js, p)
                self.assertIn('id="subNav"', html, p)

    def test_no_old_topic_links(self):
        for f in (ROOT / "js").glob("*.js"):
            self.assertNotIn('href="index.html#topic=', f.read_text(), f.name)


class Appeal(unittest.TestCase):
    def test_dismissed_appeal_counts_as_same(self):
        r = bca.appeal_stats([
            {"nodes": [node(1, 3, "징역 3년"), node(2, 1.5, "피고인의 항소를 기각한다.", "본문언급")]},
            {"nodes": [node(1, 3, "징역 3년"), node(2, 2, "원심판결을 파기한다. 징역 2년")]},
            {"nodes": [node(1, 3, "징역 3년"), node(2, 0, "원심판결을 파기한다. 무죄")]},
            {"nodes": [node(1, 3, "징역 3년", suspended=True), node(2, 2, "파기 징역 2년")]},
        ])
        self.assertEqual(r, {"down": 1, "same": 1, "up": 0, "total": 2})

    def test_published_total_adds_up(self):
        a = json.loads((ROOT / "data/analysis/meta.json").read_text())["appeal"]
        self.assertEqual(a["total"], a["down"] + a["same"] + a["up"])


if __name__ == "__main__":
    unittest.main()
