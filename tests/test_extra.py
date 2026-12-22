"""위원회 결정·특별행정심판·행정규칙: 목록 정리, 수집 재개, 배포 병합."""
import json
import sys
import tempfile
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "scripts" / "legal")]
import extra  # noqa: E402
import publish_extra  # noqa: E402
import statutes as st  # noqa: E402


class FakeApi:
    """목록 250건, 본문은 100번대만 접속 실패."""
    def __init__(self, stop_at=None):
        self.pages, self.stop_at = [], stop_at

    def get(self, service, target, **p):
        if service == "lawSearch":
            if self.stop_at and p["page"] >= self.stop_at:
                raise extra.Stop("시간 예산 소진")
            self.pages.append(p["page"])
            ids = list(range(250, 0, -1))[(p["page"] - 1) * 100:p["page"] * 100]
            return {"Nlrc": {"totalCnt": "250", "nlrc": [
                {"결정문일련번호": str(i), "제목": "○ ○ ○ 부당해고 구제신청", "사건번호": "2026부해○", "등록일": "2026.1.2"} for i in ids]}}
        if 100 <= int(p["ID"]) < 200:
            raise extra.Unreachable("끊김")
        return {"Law": "일치하는 결정문이 없습니다."} if p["ID"] == "1" else {"NlrcService": {"판정요지": "해고 사유가 인정되지 않는다", "판정결과": "전부인정"}}


class RowTest(unittest.TestCase):
    def test_row(self):
        seq, rec = extra.list_row("nlrc", {"결정문일련번호": "7", "제목": "○ ○ ○ 부당해고 구제신청", "사건번호": "2026부해1", "등록일": "2026.1.2."})
        self.assertEqual((seq, rec), ("7", ["부당해고 구제신청", "2026부해1", "2026.01.02", "노동위원회"]))
        self.assertEqual(extra.list_row("fsc", {"결정문일련번호": "8", "안건명": "조치안", "의결번호": "의결 제2024-191호"})[1][2], "2024")

    def test_text(self):
        self.assertEqual(extra.text_of("nlrc", {"a": {"판정요지": "ㅇㅇㅇㅇㅇㅇㅇ", "판정결과": "기각"}}), "판정결과: 기각.")
        self.assertEqual(extra.text_of("admrul", {"a": {"조문": {"조문내용": ["제1조(목적) 이 훈령은", ["정한다"]]}}}), "제1조(목적) 이 훈령은 정한다")
        self.assertEqual(extra.text_of("ftc", {"a": "일치하는 결정문이 없습니다."}), "")
        self.assertIsNone(extra.text_of("ftc", {"a": "점검 중입니다"}))      # 모르는 응답은 '없음'으로 적지 않는다


    def test_form_and_ordin(self):
        seq, rec = extra.list_row("ordinbyl", {"관련자치법규일련번호": "1", "별표일련번호": "21200419", "별표명": "[별지 제10호서식] 자료출납대장", "별표종류": "서식",
                                               "별표번호": "001300", "관련자치법규명": "김해시 박물관 조례", "공포일자": "20251217", "전체기관명": "경상남도 김해시",
                                               "별표서식파일링크": "/LSW/flDownload.do?gubun=ELIS&flSeq=159307511&flNm=x"})
        self.assertEqual((seq, rec), ("21200419", ["자료출납대장", "별지 제10호서식", "2025.12.17", "경상남도 김해시", "159307511", "김해시 박물관 조례"]))
        self.assertEqual(extra.list_row("ordinbyl", {"별표일련번호": "3", "별표명": "(별지 제2호서식)", "관련자치법규명": "가 조례"})[1][:2], ["가 조례 별지 제2호서식", "별지 제2호서식"])
        self.assertEqual(extra.list_row("licbyl", {"별표일련번호": "4", "별표명": "(폐업, 휴업) 신고서"})[1][0], "(폐업, 휴업) 신고서")
        self.assertEqual(extra.list_row("admbyl", {"별표일련번호": "2", "별표명": "", "별표종류": "양식", "별표번호": "000102", "관련행정규칙명": "가족관계 지침"})[1][:2],
                         ["가족관계 지침 양식 1의2", "양식 1의2"])


    def test_list_key_and_empty_page(self):
        api = mock.Mock(get=lambda *a, **k: {"OrdinSearch": {"totalCnt": "101", "law": {"자치법규일련번호": "5", "자치법규명": "가 조례"}} if k["page"] == 2 else {"totalCnt": "101"}})
        self.assertEqual(extra.fetch_page(api, "ordin", 2)[1][0][0], "5")
        with self.assertRaises(extra.Unreachable):
            extra.fetch_page(api, "ordin", 1)


class RescanTest(unittest.TestCase):
    def test_rescan_drops_gone_rows_but_keeps_list_when_short(self):
        for official, left in ((1, {"2"}), (100, {"1", "2"})):
            with tempfile.TemporaryDirectory() as tmp:
                folder = Path(tmp)
                extra.add_rows(folder, [("1", ["옛", "", "2020.01.01"])])
                extra.add_rows(folder, [("2", ["새", "", "2026.01.01"])], "next")
                extra.swap(folder, official)
                self.assertEqual({s for p in (folder / "list").glob("*.gz") for s in extra.load(p)}, left)
                self.assertFalse((folder / "next").exists())

    def test_waits_out_an_outage(self):
        api, calls = extra.Api(time.monotonic() + 9999), []

        def work():
            calls.append(1)
            if len(calls) < 3:
                raise st.Outage("끊김")
        with mock.patch.object(st.time, "sleep"):
            self.assertEqual(st.patient(api, work), "")
            self.assertEqual(len(calls), 3)
            api.deadline, calls[:] = time.monotonic() + 10, []
            self.assertEqual(st.patient(api, work), "끊김")


class CollectTest(unittest.TestCase):
    def test_resume_and_no_false_empty(self):
        with tempfile.TemporaryDirectory() as tmp, ThreadPoolExecutor(2) as pool:
            folder, st = Path(tmp) / "nlrc", {}
            with self.assertRaises(extra.Stop):
                extra.collect_list(FakeApi(stop_at=2), pool, folder, "nlrc", st, 1)
            self.assertEqual(st["page"], 2)
            api = FakeApi()
            extra.collect_list(api, pool, folder, "nlrc", st, 1)
            self.assertEqual(api.pages, [2, 3])
            self.assertEqual(len(extra.load(folder / "list" / "2026.json.gz")), 250)
            api = FakeApi()
            self.assertEqual(extra.collect_list(api, pool, folder, "nlrc", st, 1), 0)
            self.assertEqual(api.pages, [1])                                 # 새 자료가 없으면 첫 쪽만 본다
            self.assertEqual(extra.collect_text(FakeApi(), pool, folder, "nlrc"), 150)
            got = extra.load(folder / "text" / "0.json.gz")
            self.assertEqual(got["1"], "")
            self.assertNotIn("150", got)                                     # 접속 실패는 다음에 다시 받는다


class PublishTest(unittest.TestCase):
    def test_merge(self):
        with tempfile.TemporaryDirectory() as tmp:
            root, data = Path(tmp) / "v1", Path(tmp) / "data"
            (data / "archive" / "search").mkdir(parents=True)
            (data / "archive" / "manifest.json").write_text('{"totals":{"prec":1},"years":{},"sources":{}}')
            (data / "archive" / "search" / "index.json").write_text('{"total":1}')
            self.assertEqual(list(publish_extra.merge(root, data)), ["site_mb"])       # 원장이 없으면 그대로
            extra.save(root / "extra/nlrc/list/2026.json.gz", {"7": ["부당해고", "2026부해1", "2026.01.02", "노동위원회"]})
            extra.save(root / "extra/nlrc/text/0.json.gz", {"7": "해고 사유가 없다"})
            extra.save(root / "extra/kcc/list/2026.json.gz", {"8": ["가", "", "2026.01.02", "위원회"], "9": ["나", "", "2026.01.02", "위원회"]})
            extra.save(root / "extra/kcc/links.json.gz", {"8": "88"})
            extra.save(root / "extra/admrul/list/2026.json.gz", {
                "1": ["옛 고시", "", "2026.01.01", "국토교통부", "R", "현행"], "2": ["새 고시", "", "2026.02.01", "국토교통부", "R", "현행"],
                "3": ["폐지된 훈령", "", "2026.03.01", "국방부", "Q", "연혁"]})
            done = publish_extra.merge(root, data)
            self.assertEqual((done["comm"], done["rule"]), (2, 1))
            got = {r[1]: r[2] for r in publish_extra.rows(root)}
            self.assertEqual(got, {"nlrc-7": "부당해고", "kcc-8-88": "가", "admrul-2": "새 고시"})
            manifest = json.loads((data / "archive/manifest.json").read_text())
            self.assertEqual(manifest["years"]["comm"], {"2026": 2})
            self.assertEqual(json.loads((data / "archive/search/index.json").read_text())["total"], 4)

    def test_every_target_has_official_link(self):
        js = (ROOT / "js" / "law-common.js").read_text(encoding="utf-8")
        for target in extra.TARGETS:
            self.assertRegex(js, rf"\b{target}: '(\w+InfoP|flDownload)\.do\?")


class SiteSize(unittest.TestCase):
    def test_build_only_files_not_counted_and_removed_by_workflow(self):
        import tempfile
        import publish_statutes as ps
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "archive").mkdir()
            (Path(tmp) / "archive" / "a.json").write_bytes(b"12345")
            for name in ps.BUILD_ONLY:
                (Path(tmp) / name).write_bytes(b"x" * 100)
            self.assertEqual(ps.site_size(Path(tmp)), 5)
        root = Path(__file__).resolve().parents[1]
        workflow = (root / ".github" / "workflows" / "pages.yml").read_text(encoding="utf-8")
        line = next(x for x in workflow.splitlines() if "rm -f lawgo_prec.db" in x)
        self.assertEqual(line.split("rm -f ")[1].split(" && ")[0].split(), list(ps.BUILD_ONLY))
        screens = "".join(p.read_text(encoding="utf-8") for g in ("*.html", "js/*.js") for p in root.glob(g))
        for name in ps.BUILD_ONLY:
            self.assertNotIn(name, screens)


if __name__ == "__main__":
    unittest.main()
