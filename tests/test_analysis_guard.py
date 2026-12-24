"""분석 정직 표기 가드 회귀 테스트.

규칙: 통계값은 n<10이면 표시 금지, 10~29이면 소표본 참고치로 약화,
모든 값에 분모(n=) 병기. 의안 총수는 manifest.totals.bill 단일 기준.
"""
import pathlib
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]


def read(rel):
    return (ROOT / rel).read_text(encoding="utf-8")


class AnalysisGuardTest(unittest.TestCase):
    def test_common_guard_thresholds(self):
        src = read("js/law-common.js")
        self.assertIn("function sampleGuard(n)", src)
        self.assertIn("if (c < 10)", src)
        self.assertIn("if (c < 30)", src)
        self.assertIn("표본 부족", src)
        self.assertIn("소표본 참고치", src)
        self.assertIn("fmtN, sampleGuard,", src)

    def test_case_analysis_guard_and_denominator(self):
        src = read("js/case-analysis.js")
        self.assertIn("sampleGuard", src)
        self.assertIn("hidden-sample", src)
        self.assertIn("weak-sample", src)
        self.assertIn("an-den", src)
        self.assertIn("data-den", src)
        # meta를 못 받을 때 옛 건수를 지어내는 폴백 금지
        self.assertNotIn("176078", src)
        self.assertNotIn("20268", src)

    def test_home_guard_and_bill_single_source(self):
        src = read("js/law.js")
        self.assertIn("sampleGuard", src)
        # 개편 뒤 홈은 의안 총수를 싣지 않는다. 소표본 표시는 항소 통계에 붙는다.
        self.assertIn("g.weak ?", src)
        self.assertNotIn("totals.bill", src)
        self.assertNotIn("brief.bills.total_tracked", src)

    def test_statutes_bill_single_source(self):
        # 의안은 '새 법과 법안' 화면 한 곳에서만 보여 준다 — 법령 화면은 의안 건수를 따로 세지 않는다.
        src = read("js/statutes.js")
        self.assertNotIn("archive/bills.json", src)
        self.assertNotIn('data-view="bill"', read("statutes.html"))
        self.assertIn("S.summary", read("js/bills.js"))

    def test_readme_no_stale_bill_count(self):
        src = read("README.md")
        self.assertNotIn("434건", src)
        self.assertIn("totals.bill", src)


if __name__ == "__main__":
    unittest.main()
