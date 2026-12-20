"""교차검증·콘텐츠 판정 로직 회귀 테스트 (네트워크 없이 실행).

python3 -m unittest discover -s tests
"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import legal_sources as ls  # noqa: E402
import cross_validate as cv  # noqa: E402
import build_content as bc  # noqa: E402


class ParseRefs(unittest.TestCase):
    def test_carries_law_name_forward(self):
        self.assertEqual(ls.parse_refs("민법 제618조, 제623조, 주택임대차보호법 제3조의2 제2항"),
                         [("민법", "제618조"), ("민법", "제623조"), ("주택임대차보호법", "제3조의2")])

    def test_strips_amendment_parenthetical_and_old_prefix(self):
        refs = ls.parse_refs("[1] 구 조세특례제한법(2014. 1. 1. 법률 제12173호로 개정되기 전의 것) 제121조의2 / [2] 형법 제347조 제1항")
        self.assertEqual(refs, [("조세특례제한법", "제121조의2"), ("형법", "제347조")])

    def test_two_char_law_name(self):
        self.assertEqual(ls.parse_refs("형법 제250조"), [("형법", "제250조")])


class LawKey(unittest.TestCase):
    def test_alias_and_spaces(self):
        self.assertEqual(ls.law_key("주임법"), "주택임대차보호법")
        self.assertEqual(ls.law_key("상가건물 임대차보호법"), "상가건물임대차보호법")

    def test_renamed_act_maps_to_new_title(self):
        new = "전기통신금융사기피해방지및피해자산환급에관한특별법"
        self.assertEqual(ls.law_key("통신사기피해환급법"), new)
        self.assertEqual(ls.law_key("전기통신금융사기 피해 방지 및 피해금 환급에 관한 특별법"), new)


class Repealed(unittest.TestCase):
    def test_repeal_stub_detected(self):
        stub = "---\n제목: 근로기준법\n---\n# 근로기준법\n##### 제0조\n근로기준법은 이를 폐지한다.\n".encode()
        self.assertTrue(ls._is_repealed(stub))

    def test_normal_law_not_repealed(self):
        txt = ("##### 제1조 (목적)\n본문\n" * 5).encode()
        self.assertFalse(ls._is_repealed(txt))


class ParseStatute(unittest.TestCase):
    def test_articles_body_only_and_frontmatter_excluded(self):
        raw = ("---\n제목: 테스트법\n시행일자: 2026-01-01\n첨부파일:\n- 별표번호: '0001'\n  제목: 기준표\n---\n"
               "# 테스트법\n##### 제1조 (목적)\n이 법은 39를 정한다.\n##### 제2조의2 (특례)\n20분의 1\n## 부칙\n##### 제1조 (시행일)\n부칙\n").encode()
        st = ls._parse_statute(raw, "테스트법")
        self.assertEqual(st["meta"]["시행일자"], "2026-01-01")
        self.assertEqual(set(st["articles"]), {"제1조", "제2조의2"})
        self.assertEqual(st["articles"]["제1조"]["title"], "목적")
        self.assertNotIn("시행일자", st["body"])
        self.assertEqual(st["attachments"], ["기준표"])


class Sentence(unittest.TestCase):
    def test_over_50_years_is_foreign_or_error(self):
        # '징역 200년'(케냐 법원) 같은 국외 판결은 국내 법정형으로 불가능
        self.assertEqual(ls.sentence_status("살인", 2400), "exceeds")
        self.assertEqual(ls.sentence_status("살인", 600), "ok")

    def test_statutory_cap(self):
        self.assertEqual(ls.sentence_status("공무집행방해", 24), "ok")
        self.assertEqual(ls.sentence_status("공무집행방해", 276), "exceeds")
        self.assertEqual(ls.sentence_status("사기", 600), "ok")
        self.assertEqual(ls.sentence_status("사기", 601), "exceeds")


class FactTokens(unittest.TestCase):
    def test_months_accept_old_style(self):
        groups = cv.fact_tokens({"n": "6개월", "sub": ""})
        self.assertIn("6월", groups[0])

    def test_special_percent(self):
        groups = cv.fact_tokens({"n": "5%", "sub": ""})
        self.assertIn("20분의1", groups[0])

    def test_non_numeric(self):
        self.assertIsNone(cv.fact_tokens({"n": "즉시", "sub": ""}))


class Content(unittest.TestCase):
    def test_split_points(self):
        self.assertEqual(bc.split_points("[1] 가 / [2] 나"), ["가", "나"])

    def test_fmt_date(self):
        self.assertEqual(bc.fmt_date("2026.9.1"), "2026-09-01")


class Extractor(unittest.TestCase):
    """판결 보도 죄명 추출 (scripts/legal_extract.mjs — 뉴스보드와 같은 파일)."""

    def test_charge_severity_and_foreign(self):
        import json, shutil, subprocess, tempfile
        if not shutil.which("node"):
            self.skipTest("node 없음")
        cand = [{"u": "a", "t": "전 총리 내란 중요임무종사·위증 1심 징역 23년 선고", "d": "2026-12-04"},
                {"u": "b", "t": "케냐 법원, 사이비 교주에 징역 200년 선고", "d": "2026-11-06"},
                {"u": "c", "t": "경찰관 폭행 공무집행방해 30대 징역 1년6개월 선고", "d": "2026-12-01"}]
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            (d / "c.json").write_text(json.dumps(cand, ensure_ascii=False))
            (d / "b.json").write_text("{}")
            subprocess.run(["node", str(Path(__file__).resolve().parents[1] / "scripts" / "legal_extract.mjs"),
                            str(d / "c.json"), str(d / "b.json"), str(d / "o.json")], check=True, capture_output=True)
            got = {c["sources"][0]: (c["charge"], c.get("sentenceMonths")) for c in json.loads((d / "o.json").read_text())["cases"]}
        self.assertEqual(got.get("a"), ("내란", 276))
        self.assertEqual(got.get("c"), ("공무집행방해", 18))
        self.assertNotIn("b", got)


if __name__ == "__main__":
    unittest.main()
