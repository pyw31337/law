#!/usr/bin/env python3
"""상황 안내의 연결(검색·아이콘·관련 상황)과 조문 대조 기능을 확인한다."""
import json
import re
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import build_content  # noqa: E402
import check_topics  # noqa: E402
import law_taxonomy  # noqa: E402

DOC = json.loads((ROOT / "data/topics.json").read_text(encoding="utf-8"))
TOPICS = DOC["topics"]


class Topics(unittest.TestCase):
    def test_mismatch_is_found(self):
        """개정으로 숫자·제목이 달라지거나 조문이 없어지면 목록에 나온다."""
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            (d / "archive" / "law").mkdir(parents=True)
            put = lambda name, v: (d / name).write_text(json.dumps(v), encoding="utf-8")  # noqa: E731
            put("archive/statutes.json", [["1", "가법"]])
            put("archive/law/1.json", {"articles": [["제1조", "기한", "90일 이내에 한다"]]})
            fact = {"n": "60일", "basis": "가법 제1조"}
            put("topics.json", {"topics": [{"id": "x", "name": "예시", "facts": [fact, {**fact, "n": "90일"}], "statutes": [
                {"law": "가법", "art": "제1조", "title": "기한"}, {"law": "가법", "art": "제2조", "title": "없음"}]}]})
            self.assertEqual(len(check_topics.mismatches(d)), 2)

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

    def test_school_violence_is_not_labor(self):
        for title in ("학교폭력 가해학생 징계(전학) 처분 취소청구", "가해학생징계처분취소"):
            self.assertEqual(law_taxonomy.classify(title), "복지·보건")
        self.assertEqual(law_taxonomy.classify("부당징계 구제 재심판정취소"), "노동·산업안전")

    def test_case_topic_ids(self):
        js = (ROOT / "js/case-analysis.js").read_text(encoding="utf-8")
        ids = {t["id"] for t in TOPICS}
        used = re.findall(r"\['([a-z-]+)', '[가-힣]", js[js.index("CRIME_TOPIC"):js.index("function nextActionsHTML")])
        self.assertGreater(len(used), 10)
        self.assertLessEqual(set(used), ids)


if __name__ == "__main__":
    unittest.main()
