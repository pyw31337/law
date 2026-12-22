"""별표 본문 대조 회귀 테스트(네트워크 없음)."""
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import cross_validate as cv  # noqa: E402
import legal_sources as ls  # noqa: E402

TABLE = "│직접충격 소음 │(Leq) │39 │34 │ 2005년 6월 30일 공포번호 01185"
NAME = "공동주택 층간소음의 범위와 기준에 관한 규칙"
LAW = {"meta": {"시행일자": "2023-01-02", "출처": "u"}, "articles": {}, "body": "기준은 별표와 같다", "attachments": ["층간소음의 기준"]}


def check(n, items):
    with mock.patch.object(cv, "statute", lambda *_: LAW), mock.patch.object(cv, "appendix", lambda *_: items):
        return cv.fact_status("noise", 0, {"n": n, "label": "기준", "basis": NAME})["status"]


class Appendix(unittest.TestCase):
    def test_number_in_table(self):
        self.assertEqual(check("39dB", [{"title": "기준", "text": TABLE}]), "ok")

    def test_wrong_number_is_not_ok(self):
        for n in ("38dB", "18dB", "3dB"):   # 18·3 은 다른 숫자의 일부로만 있다
            self.assertEqual(check(n, [{"title": "기준", "text": TABLE}]), "in_attachment", n)

    def test_unreachable_stays_unverified(self):
        self.assertEqual(check("39dB", []), "in_attachment")

    def test_old_edition_is_not_used(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "a.json"
            p.write_text(json.dumps({NAME: {"enforced": "20230102", "items": [{"title": "t", "text": "39"}]}}))
            with mock.patch.object(ls, "APPENDIX", p), mock.patch.object(ls, "_fetch_appendix", side_effect=OSError):
                self.assertEqual(len(ls.appendix(NAME, "2023-01-02")), 1)
                self.assertEqual(ls.appendix(NAME, "2027-01-01"), [])


if __name__ == "__main__":
    unittest.main()
