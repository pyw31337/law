"""법령 확대(scripts/legal/statutes.py)와 이름 매칭·판례 연결 회귀 테스트. 네트워크를 쓰지 않는다."""
import contextlib
import importlib.util
import io
import json
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import build_archive_web as web  # noqa: E402
import build_case_analysis as analysis  # noqa: E402
import collect_statutes_articles as arts  # noqa: E402
import law_names  # noqa: E402
import publish_statutes as publish  # noqa: E402

spec = importlib.util.spec_from_file_location("legal_statutes", ROOT / "scripts/legal/statutes.py")
st = importlib.util.module_from_spec(spec)
spec.loader.exec_module(st)


def row(law_id, name, mst="1", enforced="20260101", kind="법률"):
    return {"법령ID": law_id, "법령명한글": name, "법령일련번호": mst, "시행일자": enforced,
            "공포일자": "20251231", "법령구분명": kind, "소관부처명": "법무부"}


def detail(law_id, count, enforced="20260101"):
    return {"법령": {"기본정보": {"법령ID": law_id, "시행일자": enforced}, "조문": {"조문단위": [
        {"조문여부": "전문", "조문번호": "1", "조문내용": "제1장 총칙"},
        *({"조문여부": "조문", "조문번호": str(n), "조문제목": "목적", "조문내용": f"제{n}조(목적) 내용"}
          for n in range(1, count + 1))]}}}


class FakeApi:
    """목록과 본문을 돌려주는 가짜 API. broken 에 든 요청은 접속 실패."""

    def __init__(self, current, details=None, upcoming=(), broken=()):
        self.current, self.details, self.upcoming, self.broken = current, details or {}, list(upcoming), set(broken)
        self.calls, self.pages, self.deadline = 0, [], 0

    def get(self, service, **p):
        self.calls += 1
        if service == "lawService":
            assert p["target"] == "eflaw" and p["efYd"], "시행일을 지정하지 않으면 시행 전 조문이 온다"
            if p["MST"] in self.broken:
                raise st.Unreachable("Timeout")
            return self.details[p["MST"]]
        if p.get("nw"):
            rows = self.upcoming
        else:
            self.pages.append(p["page"])
            if p["page"] in self.broken:
                raise st.Unreachable("Timeout")
            rows = self.current
        cut = rows[(p["page"] - 1) * st.PAGE: p["page"] * st.PAGE]
        return {"LawSearch": {"totalCnt": str(len(rows)), "law": cut[0] if len(cut) == 1 else cut}}


class CollectTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.out = Path(self.dir.name) / "legal/v1/statutes"

    def run_with(self, api, *extra):
        with mock.patch.object(st, "Api", lambda *_: api), \
                mock.patch.object(sys, "argv", ["statutes.py", self.dir.name, *extra]), \
                contextlib.redirect_stdout(io.StringIO()) as log:
            self.assertEqual(st.main(), 0)
        self.log = log.getvalue()
        return json.loads((self.out / "index.json").read_text(encoding="utf-8"))

    def test_stores_every_law_and_counts_whole_list(self):
        api = FakeApi([row("1", "관세법", "11"), row("2", "의료법", "12"), row("3", "수산업법 시행령", "13", kind="대통령령")],
                      {"11": detail("1", 3), "12": detail("2", 2), "13": detail("3", 0)},
                      upcoming=[row("1", "관세법", "19", "20270101")])
        ix = self.run_with(api)
        self.assertEqual(ix["official"]["total"], 3)
        self.assertEqual(ix["official"]["by_type"], {"법률": 2, "대통령령": 1})
        self.assertEqual(sorted(ix["laws"]), ["1", "2", "3"])       # 핵심 목록에 없는 시행령도 대상이다
        self.assertEqual((ix["last_run"]["ok"], ix["last_run"]["empty"], ix["last_run"]["pending"]), (2, 1, 0))
        self.assertFalse((self.out / "3.json").exists())
        self.assertEqual(ix["upcoming"]["1"][0]["enforced"], "20270101")
        self.assertIn("약사법", ix["missing"])
        saved = json.loads((self.out / "1.json").read_text(encoding="utf-8"))
        self.assertEqual((saved["count"], saved["enforced"], saved["articles"][0][0]), (3, "20260101", "제1조"))
        before = api.calls
        self.run_with(api)
        self.assertEqual(api.calls, before)      # 같은 날, 바뀐 것 없음 → 호출 0회

    def test_rescans_when_todays_list_is_incomplete(self):
        rows, bodies = [row("1", "관세법", "11"), row("2", "의료법", "12")], {"11": detail("1", 3), "12": detail("2", 2)}
        ix = self.run_with(FakeApi(rows, bodies))
        del ix["laws"]["2"]                       # 핵심 법령만 적던 이전 판이 오늘 남긴 색인
        (self.out / "index.json").write_text(json.dumps(ix), encoding="utf-8")
        self.assertEqual(self.run_with(FakeApi(rows, bodies))["laws"]["2"]["articles"], 2)

    def test_only_amended_law_is_fetched_again(self):
        self.run_with(FakeApi([row("1", "관세법", "11"), row("2", "의료법", "12")],
                              {"11": detail("1", 3), "12": detail("2", 2)}))
        ix = self.run_with(FakeApi([row("1", "관세법", "21", "20260601"), row("2", "의료법", "12")],
                                   {"21": detail("1", 4, "20260601")}), "--rescan")
        self.assertEqual((ix["laws"]["1"]["mst"], ix["laws"]["1"]["articles"]), ("21", 4))
        self.assertEqual(ix["last_run"]["ok"], 1)

    def test_scan_resumes_from_failed_page(self):
        rows = [row(str(i), f"어떤법{i}") for i in range(st.PAGE)] + [row("900", "관세법", "11")]
        ix = self.run_with(FakeApi(rows, broken={2}))
        self.assertEqual((ix["scan"]["page"], ix["laws"]), (2, {}))
        self.assertNotIn("official", ix)          # 덜 훑은 건수를 공식 건수로 적지 않는다
        self.assertIn("::warning::", self.log)
        api = FakeApi(rows, {"11": detail("900", 3), "1": detail("0", 0)})
        ix = self.run_with(api)
        self.assertEqual(api.pages, [2])
        self.assertEqual(ix["official"]["total"], 101)
        self.assertEqual(ix["laws"]["900"]["articles"], 3)

    def test_waits_and_finishes_list_in_same_run(self):
        rows = [row(str(i), f"어떤법{i}") for i in range(st.PAGE)] + [row("900", "관세법", "11")]
        api = FakeApi(rows, {"11": detail("900", 3), "1": detail("0", 0)}, broken={2})
        api.deadline = time.monotonic() + 9999
        with mock.patch.object(st.time, "sleep", lambda *_: api.broken.clear()):
            ix = self.run_with(api)
        self.assertEqual(ix["laws"]["900"]["articles"], 3)
        self.assertEqual(ix["last_run"]["stopped"], "")

    def test_keeps_previous_text_on_bad_responses(self):
        self.run_with(FakeApi([row("1", "관세법", "11")], {"11": detail("1", 10)}))
        good = (self.out / "1.json").read_text(encoding="utf-8")
        new = [row("1", "관세법", "21", "20260601")]
        for name, body in (("빈 응답", detail("1", 0, "20260601")), ("급감", detail("1", 5, "20260601")),
                           ("시행 전 본문", detail("1", 10, "20270101")), ("다른 법령", detail("7", 10, "20260601"))):
            with self.subTest(name):
                ix = self.run_with(FakeApi(new, {"21": body}), "--rescan")
                self.assertEqual((self.out / "1.json").read_text(encoding="utf-8"), good)
                self.assertTrue(ix["laws"]["1"]["problem"])
                self.assertEqual(ix["last_run"]["pending"], 1)
        ix = self.run_with(FakeApi(new, broken={"21"}), "--rescan")
        self.assertEqual((self.out / "1.json").read_text(encoding="utf-8"), good)
        self.assertEqual(ix["last_run"]["unreachable"], 1)
        ix = self.run_with(FakeApi(new, {"21": detail("1", 5, "20260601")}), "--accept", "1")
        self.assertEqual(ix["laws"]["1"]["articles"], 5)
        self.assertNotIn("problem", ix["laws"]["1"])

    def test_queue_order_and_partial_progress(self):
        want = lambda name, kind="법률", mst="9": {"want": {"name": name, "type": kind, "mst": mst, "enforced": "1"}}  # noqa: E731
        core = {law_names.key("관세법"): 0}
        laws = {"a": want("어떤 규칙", "총리령"), "b": want("어떤법 시행령", "대통령령"), "c": want("어떤법"), "d": want("관세법"),
                "e": {**want("개정된 규칙", "총리령"), "mst": "8"}}
        self.assertEqual(st.queue({"laws": laws}, core), ["e", "d", "c", "b", "a"])
        laws["a"]["empty"] = {"mst": "9", "at": st.now()}
        laws["b"]["empty"] = {"mst": "7", "at": st.now()}           # 그 뒤 개정됐으면 다시 본다
        self.assertEqual(st.queue({"laws": laws}, core), ["e", "d", "c", "b"])

    def test_error_page_is_not_read_as_empty_list(self):
        api = FakeApi([])
        api.get = lambda service, **p: {"result": "사용자 정보 검증에 실패하였습니다."}
        ix = self.run_with(api)
        self.assertNotIn("official", ix)
        self.assertIn("목록 접속 실패", ix["last_run"]["stopped"])

    def test_api_stops_after_consecutive_failures(self):
        api = st.Api(time.monotonic() + 60)
        with mock.patch.object(st.urllib.request, "urlopen", side_effect=OSError("reset")), \
                mock.patch.object(st.time, "sleep"):
            for _ in range(st.FAIL_LIMIT - 1):
                self.assertRaises(st.Unreachable, api.get, "lawSearch")
            self.assertRaises(st.Stop, api.get, "lawSearch")


class NameTest(unittest.TestCase):
    known = {law_names.key(n): n for n in ("특정범죄 가중처벌 등에 관한 법률", "의료법", "형법", "대한민국헌법", "공직선거법", "마약류 관리에 관한 법률",
                                            "아동ㆍ청소년의 성보호에 관한 법률", "도시 및 주거환경정비법")}

    def test_resolves_spellings(self):
        for raw, want, old in (("특정범죄가중처벌등에관한법", "특정범죄 가중처벌 등에 관한 법률", False),
                               ("특가법", "특정범죄 가중처벌 등에 관한 법률", False), ("구 의료법", "의료법", True),
                               ("헌법", "대한민국헌법", False), ("공직선거및선거부정방지법", "공직선거법", True),
                               ("아동·청소년의 성보호에 관한 법률", "아동ㆍ청소년의 성보호에 관한 법률", False),
                               ("구 도시정비법", "도시 및 주거환경정비법", True)):
            self.assertEqual(law_names.resolve(raw, self.known), (want, old), raw)

    def test_does_not_guess(self):
        for raw in ("증권거래법", "사회보호법", "구 마약법", "같은법", "동법", "구법", "군형법", "", "구"):
            self.assertEqual(law_names.resolve(raw, self.known), ("", False), raw)

    def test_core_list_is_complete(self):
        self.assertEqual(len(law_names.CORE), 57)
        self.assertEqual(len({law_names.key(n) for n in law_names.CORE}), 57)
        self.assertFalse({law_names.key(n) for n in law_names.CORE} & {law_names.key(n) for n in arts.LAWS})
        for name in law_names.CORE + arts.LAWS:
            self.assertIn(law_names.key(name), law_names.CATEGORY, name)


class LinkTest(unittest.TestCase):
    def test_marks_text_newer_than_judgment(self):
        laws, enforced = {"의료법": "1", "형법": "2"}, {"1": "20260101", "2": "20200101"}
        cited = [{"law": "의료법", "article": 27, "sub": 0}, {"law": "형법", "article": 347, "sub": 2},
                 {"law": "구 형법", "article": 1, "sub": 0}, {"law": "반공법", "article": 4, "sub": 0},
                 {"law": "의료법", "article": 999, "sub": 0}]
        out = analysis.link_statutes(cited, "2024.05.01", laws, enforced,
                                     {"1": {"제27조"}, "2": {"제347조의2", "제1조"}})
        self.assertEqual([(r["law_id"], r.get("past", 0)) for r in out], [("1", 1), ("2", 0), ("2", 1), ("", 0), ("", 0)])
        self.assertEqual(out[4]["gone"], 1)          # 현행에 없는 조문에는 링크를 걸지 않는다
        table = analysis.cite_table([out, out[:1] * 2])
        self.assertEqual((table["cases"], table["citations"], table["linked"], table["linked_article"]), (2, 7, 6, 5))
        self.assertEqual(table["laws"]["1"], {"n": 2, "a": {"27": 2}})     # 같은 판례의 중복 인용은 한 건
        self.assertEqual(table["laws"]["2"], {"n": 1, "a": {"347-2": 1, "1": 1}})


class WebTest(unittest.TestCase):
    def test_keeps_published_laws_when_archive_is_missing(self):
        with tempfile.TemporaryDirectory() as tmp:
            out, legal = Path(tmp) / "web", Path(tmp) / "legal"
            (out / "law").mkdir(parents=True)
            (legal / "statutes").mkdir(parents=True)
            law = {"id": "5", "name": "관세법", "enforced": "20260101", "ministry": "", "type": "법률", "count": 1,
                   "articles": [["제1조", "목적", "옛 글"]]}
            (out / "law/5.json").write_text(json.dumps(law), encoding="utf-8")
            (out / "statutes.json").write_text(json.dumps([["5", "관세법"], ["9", "민법"]]), encoding="utf-8")
            with mock.patch.object(web, "OUT", out):
                with mock.patch.dict("os.environ", {"LETSLAW_LEGAL_ROOT": ""}):
                    self.assertEqual(web.extended_statutes({"9"})[0], [law])
                (legal / "statutes/5.json").write_text(json.dumps(
                    {**law, "articles": [["제1조", "목적", "새 글"]]}), encoding="utf-8")
                (legal / "statutes/index.json").write_text(json.dumps(
                    {"upcoming": {"5": [{"enforced": "20270101"}]}}), encoding="utf-8")
                with mock.patch.dict("os.environ", {"LETSLAW_LEGAL_ROOT": str(legal)}):
                    got = web.extended_statutes({"9"})[0]
            self.assertEqual((got[0]["articles"][0][2], got[0]["upcoming"]), ("새 글", ["20270101"]))


class PublishTest(unittest.TestCase):
    def test_merges_remaining_laws_only_into_deploy_copy(self):
        with tempfile.TemporaryDirectory() as tmp:
            data, legal = Path(tmp) / "data", Path(tmp) / "legal"
            (data / "archive/law").mkdir(parents=True)
            (legal / "statutes").mkdir(parents=True)
            put = lambda p, v: p.write_text(json.dumps(v), encoding="utf-8")  # noqa: E731
            core = ["5", "관세법", 1, "20260101", "", "법률", "행정·조세"]
            put(data / "archive/statutes.json", [core])
            put(data / "archive/manifest.json", {"totals": {"statutes": 1, "articles": 1}})
            put(legal / "statutes/index.json", {"upcoming": {"7": [{"enforced": "20270101"}]}})
            for i, name, ministry in (("5", "관세법", ""), ("7", "선박안전법 시행규칙", "해양수산부"), ("8", "어떤 규정", "고용노동부")):
                put(legal / f"statutes/{i}.json", {"id": i, "name": name, "enforced": "20260101", "ministry": ministry,
                                                  "type": "법률", "articles": [["제1조", "목적", "글"]]})
            got = publish.merge(legal, data)
            rows = json.loads((data / "archive/statutes.json").read_text(encoding="utf-8"))
            self.assertEqual((got["added"], got["articles"], rows[0]), (2, 3, core))
            self.assertEqual([(r[0], r[6], r[7]) for r in rows[1:]], [("7", "행정·조세", 1), ("8", "노동·산업안전", 1)])
            self.assertFalse((data / "archive/law/5.json").exists())       # 핵심 법령은 건드리지 않는다
            self.assertEqual(json.loads((data / "archive/law/7.json").read_text(encoding="utf-8"))["upcoming"], ["20270101"])


class CollectStoreTest(unittest.TestCase):
    def test_year_shards_replace_without_duplicates(self):
        src = (ROOT / "scripts/legal/collect.py").read_text(encoding="utf-8")
        part = src[src.index("def year_of"):src.index("# 2) 국가법령정보센터 Open API")]
        saved = {}
        ns = {"re": __import__("re"), "OUT": "o", "jload": lambda p, d: saved.get(p, d), "jsave": saved.__setitem__}
        exec(part, ns)
        rec = lambda i, **m: {"id": f"decc:{i}", "meta": m}  # noqa: E731
        self.assertEqual(ns["store"]("decc", [rec(1, 의결일자="2025.09.22"), rec(2, 의결일자=""), rec(3, 의결일자="2025.01.02")]), 3)
        ns["store"]("decc", [rec(1, 의결일자="2025.09.22")])
        self.assertEqual({k: [r["id"] for r in v] for k, v in saved.items()},
                         {"o/lawgo/decc/2025.json.gz": ["decc:3", "decc:1"], "o/lawgo/decc/0000.json.gz": ["decc:2"]})


class ComposeTest(unittest.TestCase):
    def test_basic_collector_rejects_text_not_yet_in_force(self):
        info = row("1", "근로기준법", "11", "20261210")
        with mock.patch.object(arts, "fetch_json", return_value=detail("1", 3, "20270601")) as call:
            self.assertEqual(arts.ingest_law(None, "근로기준법", info)["status"], "enforced_mismatch")
        self.assertIn("target=eflaw&MST=11&efYd=20261210", call.call_args[0][0])

    def test_subitems_are_kept(self):
        unit = {"조문제목": "정의", "조문내용": "제2조(정의)", "항": {"호": [
            {"호내용": "4. 다음 각 목", "목": [{"목내용": "가. 첫째"}, {"목내용": [["나. 둘째", "계속"]]}]}, {"호내용": "5. 끝"}]}}
        self.assertEqual(arts.compose_article(unit)[1], "제2조(정의)\n4. 다음 각 목\n가. 첫째\n나. 둘째\n계속\n5. 끝")


if __name__ == "__main__":
    unittest.main()
