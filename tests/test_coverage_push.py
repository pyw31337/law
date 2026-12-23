"""요약표 갱신이 다른 작업의 수집 결과와 부딪히지 않는지 실제 git 저장소로 확인한다."""
import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ENV = {**os.environ, "RETRY_WAIT": "0", "GIT_CONFIG_GLOBAL": "/dev/null",
       **{f"GIT_{who}_{k}": v for who in ("AUTHOR", "COMMITTER") for k, v in (("NAME", "t"), ("EMAIL", "t@example.com"))}}


def git(*args, cwd):
    return subprocess.run(["git", *args], cwd=cwd, env=ENV, check=True, capture_output=True, text=True).stdout


class CoveragePush(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        git("init", "-q", "--bare", "-b", "legal", "remote", cwd=self.dir)
        self.a = self.clone("a")
        self.save(self.a, "extra/state.json", {"nlrc": {"checked": 0, "listed": 9, "official": 9}})
        self.b = self.clone("b")

    def clone(self, name):
        git("clone", "-q", f"file://{self.dir}/remote", name, cwd=self.dir)
        git("checkout", "-qB", "legal", cwd=self.dir / name)
        return self.dir / name

    def save(self, repo, path, data):
        file = repo / "legal" / "v1" / path
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(json.dumps(data), encoding="utf-8")
        git("add", "-A", cwd=repo)
        git("commit", "-qm", "data", cwd=repo)
        git("push", "-q", "origin", "HEAD:legal", cwd=repo)

    def cover(self, repo):
        subprocess.run(["bash", str(ROOT / "scripts/legal/coverage.sh"), str(repo)], env=ENV, check=True, capture_output=True)

    def published(self):
        return json.loads(git("show", "legal:coverage.json", cwd=self.dir / "remote"))["categories"]

    def test_uses_latest_state_and_keeps_other_results(self):
        self.save(self.b, "extra/state.json", {"nlrc": {"checked": 7, "listed": 9, "official": 9}})
        self.cover(self.a)                       # a 는 b 의 결과를 아직 모르는 체크아웃
        self.assertEqual(self.published()["nlrc"]["current"], 7)
        # 요약표가 바뀐 뒤에도, 그 전부터 돌던 작업의 수집 결과는 충돌 없이 올라간다
        (self.b / "legal/v1/index.json").write_text(json.dumps({"lawgo": {"prec": 5}}), encoding="utf-8")
        git("add", "-A", cwd=self.b)
        git("commit", "-qm", "data", cwd=self.b)
        git("pull", "-q", "--rebase", "origin", "legal", cwd=self.b)
        git("push", "-q", "origin", "HEAD:legal", cwd=self.b)
        self.cover(self.b)
        now = self.published()
        self.assertEqual((now["nlrc"]["current"], now["court_precedent"]["current"]), (7, 5))

    def test_retries_when_push_is_rejected(self):
        hook = self.dir / "remote" / "hooks" / "pre-receive"
        hook.write_text('#!/bin/sh\n[ -e tried ] && exit 0\ntouch tried\nexit 1\n', encoding="utf-8")
        hook.chmod(0o755)
        self.cover(self.a)
        self.assertEqual(self.published()["nlrc"]["listed"], 9)

    def test_workflows_update_after_saving(self):
        for name in ("legal-extra", "legal-archive"):
            text = (ROOT / ".github" / "workflows" / f"{name}.yml").read_text(encoding="utf-8")
            self.assertNotIn("catalog.py", text)
            self.assertLess(text.index("id: save"), text.index("coverage.sh lg"))


if __name__ == "__main__":
    unittest.main()
