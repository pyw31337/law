import sys, unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from evidence_span import evidence_span, structure_conditions, render_details_html
GOLDEN=[("보험금을 지급한다. 다만 고의인 경우 제외한다.","보험금을 지급한다.",0),("원문","없는 인용",None)]
class GoldenEvidenceTest(unittest.TestCase):
    def test_golden_spans(self):
        for src,q,start in GOLDEN: self.assertEqual(evidence_span(src,q)["start"],start)
    def test_whitespace_only_difference(self):
        src="주문\n피고는 원고에게\n  1,000원을 지급하라."
        r=evidence_span(src,"피고는 원고에게 1,000원을 지급하라.")
        self.assertEqual(src[r["start"]:r["end"]],"피고는 원고에게\n  1,000원을 지급하라.")
    def test_missing_reason(self): self.assertEqual(evidence_span("","x")["missing_reason"],"SOURCE_ABSENT")
    def test_conditions(self):
        r=structure_conditions("사고가 발생한 경우 지급한다. 다만 고의인 경우 제외한다.")
        self.assertTrue(r["conditions"]); self.assertTrue(r["exceptions"])
    def test_details_collapsed(self): self.assertIn("<details",render_details_html(evidence_span("원문","원문")))
if __name__=="__main__": unittest.main()
