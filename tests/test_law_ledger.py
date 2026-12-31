"""렛츠로(law) 정적 원장 인덱스 · 256-버킷 이름 샤드 · 갭 큐 테스트."""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import build_law_ledger as bl  # noqa: E402


def test_shard_hash_matches_lets_entity_rule():
    # lets-entity.js 와 동일한 NFKC + 소문자 + 공백 정리 + h*31+cp % 256 규칙
    assert len(bl.shard_of("가사소송법")) == 2
    assert bl.shard_of("  가사소송법 ") == bl.shard_of("가사소송법")


def test_ledger_index_and_shards_exist():
    idx_path = ROOT / "ledger" / "index.json"
    assert idx_path.exists()
    idx = json.loads(idx_path.read_text(encoding="utf-8"))
    assert idx["schema"] == "lets.ledger_index.v1"
    assert idx["owner"] == "law"
    for kind in ("statute", "precedent", "bill"):
        assert idx["kinds"][kind]["count"] > 0
        assert idx["kinds"][kind]["buckets"] == 256
        shard_dir = ROOT / "ledger" / "name-shards" / kind
        assert len(list(shard_dir.glob("*.json"))) == 256

    # 실제 법령 조회 확인: 가사소송법 -> 001206
    sh = bl.shard_of("가사소송법")
    table = json.loads((ROOT / "ledger" / "name-shards" / "statute" / f"{sh}.json").read_text(encoding="utf-8"))
    hits = table.get(bl.search_text("가사소송법"), [])
    assert any(h["id"] == "001206" for h in hits)


def test_missing_queue_exists_and_valid():
    mq_path = ROOT / "data" / "missing-queue.json"
    assert mq_path.exists()
    mq = json.loads(mq_path.read_text(encoding="utf-8"))
    assert mq["schema"] == "lets.missing_queue.v1"
    assert mq["service"] == "law"
    assert isinstance(mq["items"], list)
    assert len(mq["items"]) > 0
    assert all(it["owner"] == "insu" for it in mq["items"])
