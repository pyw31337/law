"""최신 판례 먼저 훑기 회귀 테스트 — 가짜 법제처 응답으로 lawgo() 를 돌린다(네트워크 없음)."""
import json
import sys
import tempfile
import unittest
import urllib.parse as up
from pathlib import Path
from unittest import mock

SRC = Path(__file__).resolve().parents[1] / "scripts" / "legal" / "collect.py"


def run(listing, have, page):
    """listing: 최신순 (id, 출처) 목록. 수집 뒤의 (로그, 상태)를 돌려준다."""
    code = SRC.read_text(encoding="utf-8").split("\ntasks = ")[0]
    with tempfile.TemporaryDirectory() as d, mock.patch.object(sys, "argv", ["collect.py", d]):
        g = {"__name__": "collect_test", "__file__": str(SRC)}
        exec(compile(code, str(SRC), "exec"), g)

        def get(u, t=20):
            q = dict(up.parse_qsl(up.urlparse(u).query))
            if "lawSearch" in u:
                n = int(q["page"])
                rows = listing[(n - 1) * 100:n * 100] if q["target"] == "prec" else []
                return json.dumps({"PrecSearch": {"prec": [
                    {"판례일련번호": i, "선고일자": "2026.12.01", "데이터출처명": s} for i, s in rows]}}).encode()
            return json.dumps({"PrecService": {"판시사항": "x", "판례내용": "y"}}).encode()

        g["get"], g["probe"] = get, lambda *a: True
        g["STATE"]["law_prec"] = {"page": page, "ids": list(have)}
        g["lawgo"]("test")
        return g["LOG"]["sources"]["law.go.kr"], g["STATE"]["law_prec"]


class HeadSweep(unittest.TestCase):
    def test_passes_pages_without_body(self):
        # 1쪽은 전부 국세청(본문 없음), 2쪽에 새 판례 9건, 3~5쪽은 이미 받은 판례
        nts = "국세법령정보시스템"
        listing = ([(str(9000 - i), nts) for i in range(100)]
                   + [(str(8000 - i), "대법원" if i < 9 else nts) for i in range(100)]
                   + [(str(7000 - i), "대법원") for i in range(300)])
        log, st = run(listing, {str(7000 - i) for i in range(300)}, page=6)
        self.assertEqual(log["prec_new_decisions"], 9)
        self.assertEqual(log["prec_head_pages"], 4)
        self.assertIn("8000", st["ids"])

    def test_stops_when_caught_up(self):
        listing = [(str(7000 - i), "대법원") for i in range(1000)]
        log, _ = run(listing, {i for i, _ in listing}, page=11)
        self.assertEqual((log["prec_new_decisions"], log["prec_head_pages"]), (0, 2))


if __name__ == "__main__":
    unittest.main()
