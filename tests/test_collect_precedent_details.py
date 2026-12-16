"""collect_precedent_details 실패 표시 저장 회귀 테스트.

detail_missing 키가 이미 있을 때 setdefault 로 저장하면 이번 실행에서 새로
실패한 항목이 버려져 다음 실행이 같은 항목을 반복 재시도했다.
"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import collect_precedent_details as funnel  # noqa: E402


class RecordMissingMarksTest(unittest.TestCase):
    def test_new_marks_merge_into_existing_key(self):
        state = {"detail_missing": ["prec:old"]}
        funnel.record_missing_marks(state, {"prec:new", "prec:old"})
        self.assertEqual(state["detail_missing"], ["prec:new", "prec:old"])

    def test_marks_saved_when_key_absent(self):
        state = {}
        funnel.record_missing_marks(state, {"prec:new"})
        self.assertEqual(state["detail_missing"], ["prec:new"])

    def test_workflow_runs_funnel(self):
        workflow = (
            Path(__file__).resolve().parents[1]
            / ".github" / "workflows" / "daily_ingest.yml"
        ).read_text(encoding="utf-8")
        self.assertIn("scripts/collect_precedent_details.py", workflow)


if __name__ == "__main__":
    unittest.main()
