#!/usr/bin/env python3
"""판례 심층 분석 추출기 회귀 테스트 (RULE #78).

실제 판결문에서 뽑은 표본 문장으로 고정한다. 규칙을 고치다 형량·심급이 틀어지면
`python3 -m unittest discover -s tests` 가 먼저 실패하고, 워크플로가 데이터를 만들지 않는다.
"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import case_extract as cx  # noqa: E402

SAMPLE = """
【피 고 인】 피고인
【검    사】 김검사 외 1인
【변 호 인】 변호사 이변호
【원심판결】  부산지법 2024. 10. 22. 선고 2024노1561 판결
【주    문】
피고인을 징역 2년 6월에 처한다. 다만, 이 판결 확정일로부터 3년간 위 형의 집행을 유예한다.
피고인으로부터 19,000,000원을 추징한다.
【이    유】  1. 공소사실의 요지
피고인은 2023. 5. 2. 02:00경 부산 해운대구 ○○모텔 주차장에서 피해자(여, 24세)를 폭행하였다.
원심은 피고인에게 징역 12년을 선고하였다.
판사 오세용(재판장) 임휘재 두홍륜
"""


class OrderParseTest(unittest.TestCase):
    def test_years_months(self):
        got = cx.parse_order("피고인을 징역 2년 6월에 처한다.")
        self.assertEqual(got["years"], 2.5)
        self.assertFalse(got["suspended"])

    def test_month_only(self):
        self.assertEqual(cx.parse_order("피고인을 징역 10개월에 처한다.")["years"], round(10 / 12, 2))

    def test_life_and_suspension(self):
        got = cx.parse_order("피고인 1을 무기징역에 처한다. 피고인 2를 징역 5년에 처한다.")
        self.assertTrue(got["life"])
        self.assertEqual(got["years"], 99)

    def test_execution_suspended_wording(self):
        # 실제 판결문은 '집행유예 2년'이 아니라 '집행을 유예한다'로 쓴다
        got = cx.parse_order("피고인을 징역 8월에 처한다. 다만 이 판결 확정일로부터 2년간 위 형의 집행을 유예한다.")
        self.assertTrue(got["suspended"])

    def test_fine_eok(self):
        self.assertEqual(cx.parse_order("피고인을 벌금 180억 원에 처한다.")["fine"], 18_000_000_000)


class InstanceTest(unittest.TestCase):
    def test_case_no_forms(self):
        self.assertEqual(cx.parse_case_no("2024고합123")["instance"], 1)
        self.assertEqual(cx.parse_case_no("2023노456")["instance"], 2)
        self.assertEqual(cx.parse_case_no("2024도17852")["instance"], 3)
        self.assertEqual(cx.parse_case_no("69도2260")["case_no"], "1969도2260")
        self.assertEqual(cx.parse_case_no("수원지법-2024-노-123")["case_no"], "2024노123")

    def test_court_fallback(self):
        self.assertEqual(cx.instance_of("", "대법원"), 3)
        self.assertEqual(cx.instance_of("", "서울고등법원"), 2)


class ExtractTest(unittest.TestCase):
    def setUp(self):
        self.rec = cx.analyse(SAMPLE, "2024고합77", "부산지방법원", "강제추행", "20250101")

    def test_sentence(self):
        self.assertEqual(self.rec["sentence"]["years"], 2.5)
        self.assertTrue(self.rec["sentence"]["suspended"])
        self.assertEqual(self.rec["grade"], "3년 미만")

    def test_appeal(self):
        self.assertEqual(self.rec["appeal"]["case_no"], "2024노1561")

    def test_crime_and_place(self):
        self.assertIn("성폭력", self.rec["crime"]["cats"])
        self.assertIn("숙박·모텔", self.rec["places"])
        self.assertIn("여성", self.rec["targets"])

    def test_persons(self):
        self.assertIn("이변호", self.rec["persons"]["counsel"])
        self.assertIn("오세용", self.rec["persons"]["judges"])

    def test_instance_sentences(self):
        years = [x["years"] for x in self.rec["instance_sentences"]]
        self.assertIn(12.0, years)

    def test_text_citations(self):
        cites = cx.cites_from_text("이 사건은 형법 제298조 및 성폭력범죄의 처벌 등에 관한 특례법 제10조에 해당한다.")
        laws = {c["law"] for c in cites}
        self.assertIn("형법", laws)
        self.assertIn("성폭력범죄의 처벌 등에 관한 특례법", laws)


if __name__ == "__main__":
    unittest.main()
