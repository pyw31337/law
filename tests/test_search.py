#!/usr/bin/env python3
"""검색 색인(만드는 쪽 파이썬 / 읽는 쪽 자바스크립트)과 검색어 해석 회귀 테스트."""
import gzip
import json
import random
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import build_search_lookup as bsl  # noqa: E402

ROWS = [
    # kind, seq, title, case_no, decided, court, cat, summary
    ("prec", "1", "임대차보증금", "2020다1", "2020-01-01", "대법원", "민사", "전세 계약이 끝난 뒤의 반환"),
    ("prec", "2", "사기", "2021도2", "2021-01-01", "대법원", "형사", "투자금을 가로챈 사안"),
    ("prec", "3", "손해 배상(기)", "2022다3", "2022-01-01", "대법원", "민사", "누수로 인한 손해"),
    ("prec", "4", "임금", "2023다4", "2023-01-01", "대법원", "민사", ""),
    ("detc", "5", "사기 사건 재판취소", "2019헌마5", "2019-01-01", "헌법재판소", "", ""),
]
JS = """
const fs = require('fs'), LS = require(process.argv[2]);
const [base, dictPath, input] = process.argv.slice(3);
const load = async p => { const b = fs.readFileSync(p.split('?')[0]); return p.endsWith('.gz') ? LS.unpack(b, false) : JSON.parse(b); };
const dict = JSON.parse(fs.readFileSync(dictPath));
(async () => {
  const E = LS.create(load, base), laws = await E.laws(), out = {};
  for (const q of JSON.parse(input)) {
    const p = LS.parse(q, dict), r = await E.find(p);
    const docs = await E.docs([].concat(...LS.KINDS.map(k => r.ids[k])));
    out[q] = { seqs: docs.map(d => d.seq), topic: p.topic, relaxed: r.relaxed, laws: LS.findLaws(q, laws, p) };
  }
  console.log(JSON.stringify(out));
})();
"""


@unittest.skipUnless(shutil.which("node"), "node 필요")
class SearchTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        base = Path(cls.tmp.name) / "lookup"
        cls.index, made = bsl.build(ROWS, {"2": "투자금 가로챈 피고인, 3심 기각"}, base, "b1")
        bsl.build_laws(ROOT / "data", made)
        js = Path(cls.tmp.name) / "run.js"
        js.write_text(JS, encoding="utf-8")
        queries = ["보증금", "전세 보증금 못 받았어요", "월급을 못 받았어요", "사기죄", "손해배상", "층간소음", "2021도2",
                   "누수 임금 사기", "형법 347조", "특가법", "주택임대차보호법", "형법 9999조", "음주운전 벌금", "가"]
        res = subprocess.run(["node", str(js), str(ROOT / "js/law-search.js"), f"{base}/",
                              str(ROOT / "data/search_terms.json"), json.dumps(queries)],
                             capture_output=True, text=True, check=False)
        assert res.returncode == 0, res.stderr
        cls.out = json.loads(res.stdout)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_unpack_without_browser_support(self):
        """옛 브라우저용 해제가 여러 압축 방식·크기에서 원본과 같은지 본다."""
        rng = random.Random(7)
        words = ["임대차", "보증금", "손해배상", "사기", "취득세", "\\u2460", " ", "2024다", "a", "ㆍ"]
        samples = [[], ["가"], ["".join(rng.choice(words) for _ in range(40000))], [rng.random() for _ in range(3000)],
                   ["가" * 70000], [[k, w] for k in range(400) for w in words]]
        paths = []
        for i, data in enumerate(samples):
            raw = json.dumps(data, ensure_ascii=False).encode()
            for level in (0, 1, 9):
                path = Path(self.tmp.name) / f"z{i}-{level}.gz"
                path.write_bytes(gzip.compress(raw, level, mtime=0))
                paths.append(str(path))
        code = ("const fs=require('fs'),LS=require(process.argv[1]);(async()=>{const o=[];for(const p of process.argv.slice(2)){"
                "const b=fs.readFileSync(p);o.push([await LS.unpack(b,false),await LS.unpack(b,true)])}console.log(JSON.stringify(o))})()")
        res = subprocess.run(["node", "-e", code, str(ROOT / "js/law-search.js"), *paths], capture_output=True, text=True, check=True)
        want = [[json.loads(json.dumps(d))] * 2 for d in samples for _ in range(3)]
        self.assertEqual(json.loads(res.stdout), want)

    def test_everyday_words(self):
        self.assertEqual(self.out["전세 보증금 못 받았어요"]["seqs"], ["1"])
        self.assertEqual(self.out["월급을 못 받았어요"]["seqs"], ["4"])

    def test_title_and_summary_and_spacing(self):
        self.assertEqual(self.out["사기죄"]["seqs"], ["2", "5"])
        self.assertEqual(self.out["손해배상"]["seqs"], ["3"])

    def test_case_number(self):
        self.assertEqual(self.out["2021도2"]["seqs"], ["2"])

    def test_partial_match_is_marked(self):
        self.assertFalse(self.out["보증금"]["relaxed"])
        self.assertEqual(self.out["누수 임금 사기"]["seqs"], [])      # 절반도 안 맞으면 억지로 보이지 않는다

    def test_topic_without_result(self):
        self.assertEqual(self.out["층간소음"]["seqs"], [])
        self.assertEqual(self.out["층간소음"]["topic"], "noise")
        self.assertEqual(self.out["음주운전 벌금"]["topic"], "drunk-driving")

    def test_topics_exist(self):
        ids = {t["id"] for t in json.loads((ROOT / "data/topics.json").read_text(encoding="utf-8"))["topics"]}
        terms = json.loads((ROOT / "data/search_terms.json").read_text(encoding="utf-8"))
        self.assertLessEqual({t[0] for t in terms["topics"]}, ids)

    def test_law_shortcuts(self):
        hit = self.out["형법 347조"]["laws"][0]
        self.assertEqual((hit["law"], hit["art"], hit["title"]), ("형법", "제347조", "사기"))
        self.assertIn("art=347", hit["href"])
        self.assertEqual(self.out["특가법"]["laws"][0]["law"], "특정범죄 가중처벌 등에 관한 법률")
        self.assertEqual(self.out["주택임대차보호법"]["laws"][0]["law"], "주택임대차보호법")
        self.assertIn("없는 조문", self.out["형법 9999조"]["laws"][0]["title"])

    def test_too_short(self):
        self.assertEqual(self.out["가"]["seqs"], [])


if __name__ == "__main__":
    unittest.main()
