#!/usr/bin/env python3
"""사건 헤드라인·요약 생성 규칙 회귀 테스트.

판결문 원문에 있는 사실만으로 한 줄을 만든다. 규칙을 고치다 사실이 아닌 말이
붙거나(금액·피해자·행위) 형량 표기가 틀어지면 여기서 먼저 멈춘다.
"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import case_headline as ch  # noqa: E402

SAMPLE = """
【주    문】
피고인을 징역 6년에 처한다.
【이   유】
【범죄사실】
피고인은 2019. 3. 4.경 서울 강남구에 있는 피해자 회사 사무실에서, 투자금 명목으로
피해자로부터 38억 원을 교부받아 이를 편취하였다.
피고인은 회사를 운영하던 대표이사로서 위와 같은 범행을 주도하였다.
"""

SEX = """
【주    문】
피고인을 징역 5년에 처한다.
【범죄사실】
피고인은 2021. 8. 30. 01:00경 부산 해운대구에 있는 모텔에서, 술에 취해 잠든
피해자(여, 24세)를 강간하였다.
"""

LEGAL_ONLY = """
【주    문】
상고를 모두 기각한다.
【이   유】
따라서 원심이 채증법칙을 위반하여 사실을 오인하였다는 논지는 이유 없다.
형사소송법 제364조 제4항에 의하여 상고를 기각하기로 하여 주관여법관의 일치된 의견으로 주문과 같이 판결한다.
"""


class TitleTest(unittest.TestCase):
    def test_short_title_strips_wrappers(self):
        raw = ("배상명령신청.사기 [피고인1에대하여인정된죄명특정경제범죄가중처벌등에관한법률위반(사기)]"
               ".개인정보보호법위반.국민체육진흥법위반.사기미수")
        got = ch.short_title(raw)
        self.assertTrue(got.startswith("사기 ·"))
        self.assertNotIn("인정된죄명", got)
        self.assertNotIn("배상명령신청", got)

    def test_josa(self):
        self.assertEqual(ch.josa("아내", "을", "를"), "를")
        self.assertEqual(ch.josa("금품", "을", "를"), "을")


class FactsTest(unittest.TestCase):
    def test_facts_block_prefers_crime_section(self):
        facts, src = ch.facts_block(SAMPLE)
        self.assertEqual(src, "범죄사실")
        self.assertIn("편취", facts)

    def test_core_uses_amount_near_act(self):
        facts, _ = ch.facts_block(SAMPLE)
        core, how = ch.core_phrase(facts, "사기·횡령·배임", "사기")
        self.assertIn("38억", core)
        self.assertIn("가로챈", core)

    def test_core_uses_place_and_victim(self):
        facts, _ = ch.facts_block(SEX)
        core, _ = ch.core_phrase(facts, "성폭력", "강간")
        self.assertIn("모텔에서", core)
        self.assertIn("20대 여성", core)
        self.assertIn("성폭행한", core)

    def test_lead_skips_legal_reasoning(self):
        self.assertEqual(ch.lead_sentence(LEGAL_ONLY), "")
        facts, _ = ch.facts_block(SAMPLE)
        lead = ch.lead_sentence(facts)
        self.assertIn("피고인은", lead)
        self.assertNotIn("소송법", lead)


class HeadlineTest(unittest.TestCase):
    def test_headline_shape(self):
        facts, _ = ch.facts_block(SEX)
        core, _ = ch.core_phrase(facts, "성폭력", "강간")
        rec = {"instance": 2, "sentence": {"years": 5, "suspended": False, "disposition": []},
               "crime": {"primary": "성폭력"}, "title": "강간"}
        got = ch.headline(core, "", ch.verdict_label(rec))
        self.assertTrue(got.endswith("2심 징역 5년"))
        self.assertIn("성폭행한", got)

    def test_verdict_life_and_dismiss(self):
        life = {"instance": 1, "sentence": {"years": 99, "disposition": []}}
        self.assertEqual(ch.verdict_label(life), "1심 무기징역")
        dismiss = {"instance": 3, "sentence": {"years": 0, "disposition": ["기각"]}}
        self.assertEqual(ch.verdict_label(dismiss), "3심 기각")

    def test_verdict_does_not_claim_body_mention(self):
        # 상고심 판결문이 원심 형량을 인용한 경우 이 심급의 선고형이 아니다
        rec = {"instance": 3, "sentence": {"years": 12, "source": "본문언급", "disposition": ["기각"]}}
        self.assertEqual(ch.verdict_label(rec), "3심 기각")

    def test_compose_includes_chain_line(self):
        rec = {"instance": 2, "sentence": {"years": 3, "disposition": []}, "title": "사기",
               "hl": {"core": "금품 가로챈", "who": "", "facts": "피고인은 피해자를 속여 돈을 받았다"}}
        got = ch.compose(rec, None, None, [{"instance": 1, "label": "징역 5년"},
                                          {"instance": 2, "label": "징역 3년"}])
        self.assertIn("1심 징역 5년 → 2심 징역 3년", got["summary"])
        self.assertEqual(got["source"], "auto")

    def test_compose_uses_news_first(self):
        rec = {"instance": 1, "sentence": {"years": 5, "disposition": []}, "title": "사기",
               "hl": {"core": "금품 가로챈", "who": "", "facts": ""}}
        got = ch.compose(rec, None, [{"t": "회삿돈 38억 횡령한 대표 징역 6년", "u": "", "d": "", "s": ""}])
        self.assertEqual(got["headline"], "회삿돈 38억 횡령한 대표 징역 6년")
        self.assertEqual(got["source"], "news")


if __name__ == "__main__":
    unittest.main()
