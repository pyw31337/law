"""역대 법안 원장 회귀 테스트.

지키려는 것:
  1) 정부(대통령) 매핑이 재임 기간 경계에서 정확하다(권한대행 기간 포함).
  2) 특별법 판정이 '특별시·특별자치도'를 특별법으로 세지 않는다.
  3) 부동산 판정이 '평등기본법' 같은 단어 속 '등기'에 끌려가지 않는다.
  4) 확인할 수 없는 과거 장관은 비워 두고 추정하지 않는다.
  5) 내보낸 상호 원장 JSON 이 약속한 스키마를 지킨다.
"""
import json
import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import collect_laws_ledger as L  # noqa: E402


class GovernmentTest(unittest.TestCase):
    def setUp(self):
        self.govs = L.load_reference("governments.json").get("governments") or []

    def label(self, date):
        g = L.government_at(date, self.govs)
        return g.get("label") if g else None

    def test_current_government_start(self):
        self.assertEqual(self.label("2025-06-04"), "이재명 정부")
        self.assertEqual(self.label("2025-06-03"), "윤석열 정부(이주호 권한대행)")

    def test_impeachment_boundary(self):
        # 2024-12-14 탄핵소추 의결로 직무정지 → 권한대행 체제
        self.assertEqual(self.label("2024-12-13"), "윤석열 정부")
        self.assertEqual(self.label("2024-12-14"), "윤석열 정부(한덕수 권한대행)")
        self.assertEqual(self.label("2025-04-04"), "윤석열 정부(최상목 권한대행)")

    def test_old_government(self):
        self.assertEqual(self.label("2016-01-02"), "박근혜 정부")
        self.assertEqual(self.label("2017-03-10"), "박근혜 정부(황교안 권한대행)")

    def test_no_date(self):
        self.assertIsNone(self.label(""))


class SpecialLawTest(unittest.TestCase):
    def test_special_law_names(self):
        self.assertTrue(L.special_law("전세사기피해자 지원 및 주거안정에 관한 특별법 일부개정법률안"))
        self.assertTrue(L.special_law("가정폭력범죄의 처벌 등에 관한 특례법 일부개정법률안"))
        self.assertTrue(L.special_law("준공미필기존건축물정리에관한특별조치법안"))

    def test_special_city_is_not_special_law(self):
        self.assertFalse(L.special_law("세종특별자치시 설치 등에 관한 법률 일부개정법률안"))
        self.assertFalse(L.special_law("주택법 일부개정법률안"))

    def test_law_class(self):
        self.assertEqual(L.law_class("조세특례제한법 일부개정법률안"), "특례법")
        self.assertEqual(L.law_class("주택법 일부개정법률안"), "일반법")


class RealEstateTest(unittest.TestCase):
    def test_rental(self):
        self.assertEqual(L.re_category("주택임대차보호법 일부개정법률안"), "임대차·전세사기")
        self.assertEqual(L.re_category("전세사기피해자 지원 및 주거안정에 관한 특별법 일부개정법률안"), "임대차·전세사기")

    def test_equality_law_is_not_registration(self):
        self.assertEqual(L.re_category("양성평등기본법 일부개정법률안"), "")

    def test_generic_tax_law_not_real_estate(self):
        self.assertEqual(L.re_category("국세기본법 일부개정법률안"), "")

    def test_real_estate_tax(self):
        self.assertEqual(L.re_category("종합부동산세법 일부개정법률안"), "세제")

    def test_rebuild(self):
        self.assertEqual(L.re_category("도시 및 주거환경정비법 일부개정법률안"), "재건축·정비")

    def test_anchor(self):
        self.assertIsNotNone(__import__("re").search(L.RE_ANCHOR, "부동산 실권리자명의 등기에 관한 법률"))
        self.assertIsNone(__import__("re").search(L.RE_ANCHOR, "연구실 안전환경 조성에 관한 법률"))


class MinisterTest(unittest.TestCase):
    def test_known_ministry(self):
        table = L.load_reference("ministers.json")
        hit = L.minister_at(table, "국토교통부", "2020-01-05")
        self.assertIsNotNone(hit)
        self.assertEqual(hit["name"], "김현미")

    def test_unknown_period_is_empty(self):
        table = L.load_reference("ministers.json")
        self.assertIsNone(L.minister_at(table, "국토교통부", "1990-01-01"))
        self.assertIsNone(L.minister_at({"ministries": {}}, "국토교통부", "2021-01-05"))

    def test_never_guesses_a_name(self):
        table = L.load_reference("ministers.json")
        hit = L.minister_at(table, "국토교통부", "2019-01-01")
        if hit:
            self.assertTrue(hit["name"])


class ExportTest(unittest.TestCase):
    def test_summary_schema(self):
        path = ROOT / "data" / "laws_ledger_summary.json"
        if not path.exists():
            self.skipTest("원장 내보내기 전")
        doc = json.loads(path.read_text(encoding="utf-8"))
        self.assertEqual(doc["schema"], "letslaw.laws_ledger.summary.v2")
        self.assertGreater(doc["bills_total"], 100000)
        self.assertTrue(doc["ages"])
        self.assertTrue(any(g["g"] == "이재명 정부" for g in doc["governments"]))

    def test_cross_ledger_schema(self):
        path = ROOT / "data" / "cross_real_estate_laws.json"
        if not path.exists():
            self.skipTest("원장 내보내기 전")
        doc = json.loads(path.read_text(encoding="utf-8"))
        self.assertEqual(doc["schema"], "letslaw.cross_real_estate_laws.v2")
        self.assertEqual(doc["count"], len(doc["bills"]))
        first = doc["bills"][0]
        for key in ("no", "name", "status", "government", "ministry", "propose_dt"):
            self.assertIn(key, first)

    def test_case_keyword_schema(self):
        path = ROOT / "data" / "law_case_keywords.json"
        if not path.exists():
            self.skipTest("원장 내보내기 전")
        doc = json.loads(path.read_text(encoding="utf-8"))
        self.assertEqual(doc["schema"], "letslaw.law_case_keywords.v1")
        self.assertTrue(doc["laws"])
        self.assertTrue(doc["laws"][0]["keywords"])

    def test_web_files_are_compact(self):
        core = ROOT / "data" / "laws" / "core.json"
        if not core.exists():
            self.skipTest("원장 내보내기 전")
        doc = json.loads(core.read_text(encoding="utf-8"))
        self.assertEqual(len(doc["fields"]), 13)
        self.assertEqual(len(doc["rows"][0]), 13)


class UiContractTest(unittest.TestCase):
    def test_bills_page_wiring(self):
        html = (ROOT / "bills.html").read_text(encoding="utf-8")
        for need in ("js/bills.js", "js/laws-alert.js", "css/bills.css", "data-page=\"bills\""):
            self.assertIn(need, html)

    def test_alert_banner_on_home_and_statutes(self):
        for page in ("index.html", "statutes.html"):
            src = (ROOT / page).read_text(encoding="utf-8")
            self.assertIn('id="lawAlert"', src, page)
            self.assertIn("js/laws-alert.js", src, page)

    def test_nav_has_bills(self):
        src = (ROOT / "js" / "law-common.js").read_text(encoding="utf-8")
        self.assertIn("'bills.html'", src)


if __name__ == "__main__":
    unittest.main()
