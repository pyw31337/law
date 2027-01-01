import copy
import hashlib
import importlib.util
import json
import tempfile
import unicodedata
import unittest
from datetime import datetime
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
SERVICE = "law"
QUEUES = ["data/missing-queue.json"]
spec = importlib.util.spec_from_file_location("law_queue_generator", ROOT / "scripts/build_law_ledger.py")
generator = importlib.util.module_from_spec(spec)
spec.loader.exec_module(generator)


def assert_conforming(item, service):
    allowed = {
        "id", "name", "entity_kind", "owner", "source_service", "context_url",
        "context_snippet", "count", "status", "reason", "first_seen", "last_seen",
        "raw_id", "candidates", "ext",
    }
    assert set(item) <= allowed
    normalized = " ".join(unicodedata.normalize("NFKC", item["name"]).lower().split())
    if item["entity_kind"] == "metro_station" and len(normalized) > 1:
        normalized = normalized.removesuffix("역").strip()
    expected = hashlib.sha1(
        f"{service}|{item['entity_kind']}|{normalized}".encode("utf-8")
    ).hexdigest()[:12]
    assert item["id"] == expected
    assert item["source_service"] == service
    assert item["status"] == "open"
    assert item["reason"] in {"not_found", "ambiguous", "stale", "invalid"}
    assert isinstance(item["ext"], dict)
    if item["reason"] == "ambiguous":
        assert isinstance(item["candidates"], list)


class MissingQueueStandardTest(unittest.TestCase):
    def test_committed_missing_queue_conforms(self):
        for rel in QUEUES:
            doc = json.loads((ROOT / rel).read_text(encoding="utf-8"))
            self.assertEqual(doc["schema"], "lets.missing_queue.v1")
            self.assertEqual(doc["service"], SERVICE)
            for item in doc["items"]:
                assert_conforming(item, SERVICE)
        if len(QUEUES) == 2:
            self.assertEqual((ROOT / QUEUES[0]).read_bytes(), (ROOT / QUEUES[1]).read_bytes())

    def test_special_reasons_and_extra_fields(self):
        base = {
            "name": "  ＡＢＣ   테스트 ",
            "entity_kind": "person",
            "owner": "people",
            "source_service": SERVICE,
            "context_url": "https://example.test/",
            "count": 1,
            "first_seen": "2026-12-31",
            "last_seen": "2026-12-31",
            "reason": "owner_shard_unavailable",
            "legacy_detail": "detail",
        }
        original = copy.deepcopy(base)
        item = generator.standardize_missing_item(base)
        assert_conforming(item, SERVICE)
        self.assertEqual(item["reason"], "not_found")
        self.assertEqual(item["ext"], {"cause": "owner_shard_unavailable", "legacy_detail": "detail"})
        self.assertEqual(base, original)

        ambiguous = generator.standardize_missing_item({
            **base, "reason": "ambiguous", "candidates": [{"id": "1"}, {"id": "2"}]
        })
        assert_conforming(ambiguous, SERVICE)
        self.assertEqual(len(ambiguous["candidates"]), 2)

    def test_generator_emits_standard_items(self):
        for live in (False, True):
            with self.subTest(live=live), tempfile.TemporaryDirectory() as tmpdir:
                tmp_path = Path(tmpdir)
                (tmp_path / "insurance_disputes_db.json").write_text(json.dumps({
                    "cases": [
                        {"id": "c1", "title": "삼성화재 실손보험 약관해석"},
                        {"id": "c2", "title": "실손보험"},
                    ]
                }), encoding="utf-8")
                with mock.patch.object(generator, "DATA", tmp_path), \
                        mock.patch.object(generator, "check_insu_index_live", lambda: live):
                    doc = generator.build_missing_queue(datetime(2026, 12, 31, tzinfo=generator.KST))
                self.assertEqual({x["entity_kind"] for x in doc["items"]}, {"insu_insurer", "insu_scene"})
                for item in doc["items"]:
                    assert_conforming(item, SERVICE)
                    self.assertEqual(item["reason"], "not_found")
                    self.assertEqual(item["ext"], {} if live else {"cause": "owner_shard_unavailable"})
                self.assertEqual(next(x for x in doc["items"] if x["name"] == "실손보험")["count"], 2)


if __name__ == "__main__":
    unittest.main()
