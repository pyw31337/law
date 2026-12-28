"""사건 팝업 상세화·인물 링크 회귀 테스트."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
COMMON = (ROOT / "js" / "law-common.js").read_text(encoding="utf-8")
ANALYSIS = (ROOT / "js" / "case-analysis.js").read_text(encoding="utf-8")


def test_detail_fields_all_referenced():
    sample = next((ROOT / "data" / "analysis" / "detail").glob("*.json"))
    records = json.loads(sample.read_text(encoding="utf-8"))
    keys = set()
    for rec in records.values():
        keys.update(rec.keys())
    for key in keys:
        assert key in COMMON, f"상세 필드 {key}가 팝업 렌더러에 없습니다"
    # 모르는 새 필드도 기타 기록으로 빠짐없이 보여준다
    assert "기타 기록" in COMMON
    assert "Object.entries(d)" in COMMON


def test_statutes_not_truncated():
    assert "statutes.slice(0, 6)" not in COMMON
    assert "적용 법조문" in COMMON
    assert "사건 경위" in COMMON
    assert "심급별 형량 변화" in COMMON
    assert "주문" in COMMON
    assert "맡은 사람들" in COMMON


def test_people_link_only_when_unique_and_role_matches():
    assert "https://pyw31337.github.io/people" in COMMON
    assert "/person.html?id=" in COMMON
    assert "/data/search/exact/" in COMMON
    # 이름 정확 일치 + 역할 일치 후보가 정확히 1명일 때만 연결
    assert "r[1] === name" in COMMON
    assert "cands.length !== 1" in COMMON
    assert "PERSON_ROLE_RE" in COMMON


def test_both_popups_use_shared_detail():
    assert "caseDetailHTML(d)" in COMMON
    assert "L.caseDetailHTML(d)" in ANALYSIS
    assert "L.linkCasePeople(document, court)" in ANALYSIS
