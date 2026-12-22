#!/usr/bin/env python3
"""민사·행정 사건에 '혐의'·'피고인'·형량이 붙지 않는지 확인한다."""
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import build_case_analysis as bca  # noqa: E402
import case_headline as ch  # noqa: E402
import record_observability as obs  # noqa: E402
from case_extract import is_criminal  # noqa: E402


class CivilLabels(unittest.TestCase):
    def test_case_code(self):
        for no in ("2024도1", "2020노2", "2020고합3", "2020재노12", "85감도356", "2019고단1, 2019고단2"):
            self.assertTrue(is_criminal(no), no)
        for no in ("2022다247378", "2024두66181", "2024구합70753", "2020므1", "2020후1", "2023다1, 2", "2020재다5", ""):
            self.assertFalse(is_criminal(no), no)

    def test_stored_criminal_words_are_dropped(self):
        rec = {"id": "prec:1", "seq": "1", "case_no": "2022다247378", "title": "구상금등", "instance": 3,
               "sentence": {"years": 3, "disposition": ["파기"]}, "crime": {"primary": "조세·경제", "cats": ["조세·경제"]},
               "hl": {"core": "구상금등 혐의", "who": "", "facts": "", "how": "title"}}
        out = ch.compose(bca.neutralize(rec), None, None, None)
        self.assertTrue(out["headline"].startswith("구상금등"))
        for word in ("혐의", "피고인", "징역"):
            self.assertNotIn(word, out["headline"] + out["summary"])

    def test_court_note_is_used(self):
        self.assertEqual(ch.civil_headline("손해배상(기)[선하증권 없이 물품을 내준 창고업자의 책임이 문제된 사건]", "3심 파기"),
                         "선하증권 없이 물품을 내준 창고업자의 책임이 문제된 사건, 3심 파기")

    def test_repeated_names_and_appeal_instance(self):
        self.assertEqual(ch.civil_headline("재산세등부과처분취소·재산세등부과처분취소", "3심 기각"), "재산세등부과처분취소, 3심 기각")
        rec = bca.neutralize({"case_no": "2025나10523", "instance": 1})
        self.assertEqual(rec["instance"], 2)

    def test_quality_is_measured(self):
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp) / "analysis" / "detail"
            d.mkdir(parents=True)
            (d / "2022.json").write_text(json.dumps({
                "1": {"case_no": "2022다1", "title": "구상금", "hl": "구상금 혐의"},
                "2": {"case_no": "2022다2", "title": "구상금", "hl": "구상금, 3심 기각"},
                "3": {"case_no": "2022도3", "title": "사기", "hl": "사기 혐의"}}), encoding="utf-8")
            q = obs.measure_quality(Path(tmp))
        self.assertEqual((q["checked"], q["total"], q["issues"]["civil_with_crime_words"]), (3, 1, 1))


if __name__ == "__main__":
    unittest.main()
