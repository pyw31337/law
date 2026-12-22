"""수집기가 '성공'으로 끝나면서 진도가 나가지 않던 문제의 회귀 테스트 (2026-12-22 점검).

1) 의안번호 상한이 고정돼 새 의안이 빠졌다            → 마지막 번호 뒤를 계속 확인한다
2) 한 번 '공포 전'으로 확인된 법안을 다시 보지 않았다  → 현재 국회분은 매번 다시 확인한다
3) 법령 확인 순서가 하루 한 칸씩만 돌았다             → 오래 확인하지 않은 법령부터 본다
4) 판례 전문 접속 실패를 '전문 없음'으로 남겼다        → 구분하고, 목록을 자르지 않는다
5) 보도 없음을 기록하지 않아 같은 사건만 검색했다      → 기록하고 다음 사건으로 넘어간다
"""
import json
import sqlite3
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import build_case_news as N  # noqa: E402
import collect_laws_ledger as L  # noqa: E402
import collect_precedent_details as D  # noqa: E402
import collect_statutes_articles as A  # noqa: E402

AGE = L.CURRENT_AGE
LO = L.BILL_RANGES[AGE][0]


def bill(no, result=""):
    return {"BILL_ID": f"B{no}", "BILL_NO": str(no), "AGE": str(AGE), "BILL_NAME": "시험법안", "PROC_RESULT_CD": result}


class LedgerCase(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        for name, value in (("DATA", root), ("DB_PATH", root / "l.db"), ("STATE_PATH", root / "s.json")):
            p = mock.patch.object(L, name, value)
            p.start()
            self.addCleanup(p.stop)
        self.conn = L.db()
        self.addCleanup(self.conn.close)

    def seed(self, *nos):
        L._save_rows(self.conn, [bill(n) for n in nos], "t0")

    def refresh(self, server, budget=60):
        with mock.patch.object(L, "_bill_by_no", side_effect=server):
            return L.refresh_current(self.conn, AGE, time.time() + budget, 4, "t1")


class NewBillTest(LedgerCase):
    def test_collects_past_known_max_and_across_gaps(self):
        self.seed(LO)
        have = {LO: bill(LO), LO + 30: bill(LO + 30), LO + 180: bill(LO + 180), LO + 350: bill(LO + 350)}
        info = self.refresh(lambda age, no: have.get(no))
        self.assertEqual(info["new"], 3)
        self.assertEqual(info["max_after"], LO + 350)
        self.assertIsNone(info["stopped"])

    def test_pending_result_is_refreshed(self):
        self.seed(LO)
        self.refresh(lambda age, no: bill(no, "원안가결") if no == LO else None)
        self.assertEqual(self.conn.execute("SELECT proc_result FROM bills").fetchone()[0], "원안가결")

    def test_outage_stops_and_numbers_are_retried(self):
        self.seed(LO)

        def down(age, no):
            raise RuntimeError("down")
        info = self.refresh(down)
        self.assertEqual(info["stopped"], "api_unavailable")
        self.assertGreater(info["failed_nos"], 0)
        info = self.refresh(lambda age, no: bill(no) if no == LO + 5 else None)
        self.assertEqual(info["failed_nos"], 0)
        self.assertEqual(info["max_after"], LO + 5)

    def test_meta_survives_close(self):
        L.set_meta(self.conn, "k", 7)
        other = L.db()
        self.assertEqual(L.get_meta(other, "k"), 7)
        other.close()

    def test_finished_assembly_is_not_rescanned(self):
        with self.conn:
            self.conn.execute("INSERT INTO bills(bill_id,bill_no,age) VALUES('x','2100001',21)")
        with mock.patch.object(L, "_bill_by_no", side_effect=AssertionError("호출 금지")):
            out = L.stage_list([21], 5, 2)
        self.assertIn("skipped", out["ages"][21])


class PromulgationRecheckTest(LedgerCase):
    def test_waiting_bill_is_checked_again(self):
        self.seed(LO)
        with self.conn:
            self.conn.execute("UPDATE bills SET proc_result='원안가결', prom_dt=''")
            self.conn.execute("INSERT INTO bills(bill_id,bill_no,age,proc_result,prom_dt) VALUES('old','2100001',21,'원안가결','')")
        L.save_state({"list": {}, "prom": {"done_ids": [f"B{LO}"]}, "runs": []})
        with mock.patch.object(L, "api", return_value=(1, [{"PROM_DT": "2026-12-20", "PROM_NO": "1"}])):
            out = L.stage_prom(30, workers=2)
        self.assertEqual(out["requested"], 1)
        got = dict(self.conn.execute("SELECT bill_id, prom_dt FROM bills"))
        self.assertEqual(got, {f"B{LO}": "2026-12-20", "old": ""})


class StatuteRotationTest(unittest.TestCase):
    def test_every_law_checked_within_three_runs(self):
        book, budget, seen = {}, 20, set()
        for day in range(3):
            for name in A.by_oldest_check(A.LAWS, book)[:budget]:
                book[A.norm(name)] = {"checked_at": f"2026-12-{day + 1:02d}"}
                seen.add(name)
        self.assertEqual(seen, set(A.LAWS))


class PrecedentDetailTest(unittest.TestCase):
    def test_missing_list_is_not_truncated(self):
        state = {"detail_missing": [f"prec:{i:06d}" for i in range(5000)]}
        D.record_missing_marks(state, {"prec:999999"})
        self.assertEqual(len(state["detail_missing"]), 5001)

    def test_connection_error_is_not_missing(self):
        with mock.patch.object(D, "urlopen", side_effect=D.URLError("reset")), mock.patch.object(D.time, "sleep"):
            with self.assertRaises(D.FetchFailed):
                D.fetch_detail("1")

    def test_gives_up_after_repeated_failures(self):
        state = {}
        self.assertEqual(D.record_failures(state, {"a", "b"}, set()), set())
        self.assertEqual(D.record_failures(state, {"a"}, {"b"}), set())
        self.assertEqual(D.record_failures(state, {"a"}, set()), {"a"})
        self.assertEqual(state["detail_failures"], {})

    def test_tax_style_numbers_go_last(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "p.db"
            con = sqlite3.connect(path)
            con.execute("CREATE TABLE lawgo_decisions(id,case_no,title,court,decided,refs)")
            con.executemany("INSERT INTO lawgo_decisions VALUES(?,?,'','',?,'')", [
                ("prec:1", "서울행정법원-2024-구단-1", "2026.12.01"), ("prec:2", "", "0001.01.01"),
                ("prec:5", "서울행정법원2024구합358", "2026.11.01"),
                ("prec:3", "2020다1", "2020.01.01"), ("prec:4", "2020도1", "2020.01.01")])
            con.commit()
            con.close()
            with mock.patch.object(D, "SOURCE_DB", path):
                got = [r[0] for r in D.candidates(10, "auto", set())]
        self.assertEqual(got, ["prec:4", "prec:3", "prec:1", "prec:5", "prec:2"])


class CaseNewsTest(unittest.TestCase):
    ROWS = [(f"prec:{i}", f"2020고합{i}", "2020.01.01", 30 - i) for i in range(6)]

    def test_no_news_cases_are_skipped_until_recheck(self):
        checked = {"2020고합0": "2026-12-20", "2020고합1": "2026-01-01"}
        got = [r[1] for r in N.pick(self.ROWS, {"2020고합2": [1]}, checked, 3, "2026-12-22")]
        self.assertEqual(got, ["2020고합3", "2020고합4", "2020고합5"])
        got = [r[1] for r in N.pick(self.ROWS, {}, checked, 9, "2026-12-22")]
        self.assertEqual(got[-1], "2020고합1")
        self.assertNotIn("2020고합0", got)

    def test_blocked_request_is_not_recorded_as_no_news(self):
        def fake(query, timeout=20):
            return None if "고합0" in query else []
        with tempfile.TemporaryDirectory() as tmp, \
                mock.patch.object(N, "OUT", Path(tmp)), mock.patch.object(N, "CACHE_PATH", Path(tmp) / "c.json"), \
                mock.patch.object(N, "candidates", return_value=self.ROWS[:2]), \
                mock.patch.object(N, "rss", side_effect=fake), mock.patch.object(N.time, "sleep"), \
                mock.patch.object(sys, "argv", ["x"]), mock.patch("case_store.load_all", return_value={}):
            N.main()
            cache = json.loads((Path(tmp) / "c.json").read_text(encoding="utf-8"))
        self.assertEqual(list(cache["checked"]), ["2020고합1"])


if __name__ == "__main__":
    unittest.main()
