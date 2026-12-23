"""목록 제목을 다듬는 규칙(js/law-common.js listHeadline)이 법률 문장의 뜻이나 글자를 훼손하지 않는지 확인한다."""
import json
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CASES = [
    ("임차인이 건물 조기명도 요구를 받고 보상금을 받는 경우 기타소득의 범위", None),
    ("명목 여하에 상관없이 사건 공급계약은 합의해제에 따라 소급적으로 소멸함", None),
    ("이 사건 토지의 취득이 비과세 대상인지 여부", "토지의 취득이 비과세 대상인지 여부"),
    ("이 사건의 쟁점은 취득세 감면 대상인지 여부임", None),
    ("실물거래가 없는 허위의 세금계산서로 봄이 상당함.", "실물거래가 없는 허위의 세금계산서로 봄"),
    ("대출이자는 필요경비로 열거되어 있지 아니하므로 필요경비로 인정할 수 없음", None),
    ("배우자로부터 주식을 매입하여 소각한 경우 의제배당 과세 여부", None),
    ("손해배상(의)(혈우병 치료제에 의한 에이즈바이러스 감염 논란 사건)", None),
    ("(심리불속행) 가공거래에 해당하는 세금계산서임", "가공거래에 해당하는 세금계산서임"),
    ("심리불속행 판결의 확정 시기가 언제인지 여부", None),
    ("특정범죄가중처벌등에관한법률위반·도로교통법위반피고사건", None),
    ("해고무효확인[취업규칙의 불이익변경에 근로자 동의가 필요한지 여부가 문제된 사안]", "취업규칙의 불이익변경에 근로자 동의가 필요한지 여부"),
]


@unittest.skipUnless(shutil.which("node"), "node 필요")
class ListHeadline(unittest.TestCase):
    def test_meaning_is_kept(self):
        src = (ROOT / "js" / "law-common.js").read_text(encoding="utf-8")
        end = "    return head || it.title;\n  }"
        start = src.index("  const HL_TYPES")
        code = src[start:src.index(end, start) + len(end)]
        run = subprocess.run(["node", "-e", code + "\nconsole.log(JSON.stringify(JSON.parse(process.argv[1]).map(title => listHeadline({ t: 'prec', title }))))",
                              json.dumps([c[0] for c in CASES])], check=True, capture_output=True, text=True)
        for (title, want), got in zip(CASES, json.loads(run.stdout)):
            self.assertEqual(got, want or title)


if __name__ == "__main__":
    unittest.main()
