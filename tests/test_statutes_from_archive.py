"""저장 법령을 legal 브랜치 보관본으로 갱신하는지 확인한다."""
import json
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import collect_statutes_articles as cs  # noqa: E402

LAW = {"id": "001", "name": "상법", "type": "법률", "ministry": "법무부", "mst": "9", "promulgated": "20250909",
       "enforced": "20260910", "articles": [["제1조", "목적", "제1조(목적) 새 글"], ["제341조의4", "소각", "제341조의4(소각) ① 가"]]}


class FromArchive(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.base = Path(self.tmp.name) / "statutes"
        self.base.mkdir()
        self.conn = sqlite3.connect(":memory:")
        self.addCleanup(self.conn.close)
        cs.ensure_schema(self.conn)
        self.conn.execute("INSERT INTO articles (id, law_id, law_name, art_no, content) VALUES ('001:제542조의15','001','상법',542,'시행 전')")

    def put(self, want=None, **head):
        h = {"name": "상법", "mst": "9", "enforced": "20260910", "fmt": cs.FORMAT, **head}
        h["want"] = want or {"mst": h["mst"], "enforced": h["enforced"]}
        (self.base / "index.json").write_text(json.dumps({"laws": {"001": h}}), encoding="utf-8")
        (self.base / "001.json").write_text(json.dumps(LAW), encoding="utf-8")
        return cs.archived_laws(self.tmp.name)

    def test_replaces_articles_then_unchanged(self):
        path, book = self.put()["상법"], {}
        self.assertEqual(cs.from_archive(self.conn, "상법", path, book)["status"], "ok")
        rows = self.conn.execute("SELECT id, art_no, art_sub, content, body FROM articles ORDER BY art_no").fetchall()
        self.assertEqual([r[0] for r in rows], ["001:제1조", "001:제341조의4"])     # 시행 전 조문은 사라진다
        self.assertEqual(rows[1][1:3], (341, "제341조의4"))
        self.assertEqual(cs.from_archive(self.conn, "상법", path, book)["status"], "unchanged")

    def test_falls_back_to_api(self):
        self.assertEqual(cs.archived_laws(""), {})
        self.assertEqual(self.put(want={"mst": "10", "enforced": "20270101"}), {})  # 새 본문을 아직 못 받음
        path = self.put()["상법"]
        self.assertIsNone(cs.from_archive(self.conn, "상법", path, {"상법": {"enforced": "20270101"}}))
        path.write_text("{", encoding="utf-8")
        self.assertIsNone(cs.from_archive(self.conn, "상법", path, {}))


if __name__ == "__main__":
    unittest.main()
