"""Exercise the push gate with a local bare remote and a tiny test runner."""

import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest


TOOLS = Path(__file__).resolve().parents[1] / "tools"


class PrePushTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(prefix="tachyon push ")
        self.addCleanup(folder.cleanup)
        root = Path(folder.name)
        self.repo = root / "working copy"
        self.repo.mkdir()
        self.log = root / "tested"
        self.log.touch()
        # These tests also run inside a real push. Never inherit its Git state.
        self.env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        self.env.update(HOME=str(root), XDG_CONFIG_HOME=str(root), GIT_CONFIG_NOSYSTEM="1",
                        GIT_CONFIG_GLOBAL=os.devnull, GIT_ALLOW_PROTOCOL="file")
        remote = root / "remote.git"
        self.git("init", "--bare", str(remote))
        self.git("init", "-b", "main")
        self.git("config", "user.name", "Tachyon tests")
        self.git("config", "user.email", "test@example.invalid")
        self.git("config", "tachyon.python", sys.executable)
        self.git("remote", "add", "origin", str(remote))

        self.hook = self.repo / ".git/hooks/pre-push"
        self.hook.parent.mkdir(exist_ok=True)
        shutil.copyfile(TOOLS / "pre-push", self.hook)
        self.hook.chmod(0o755)
        runner = self.repo / "tools/test_mac.py"
        runner.parent.mkdir()
        for script in ("setup-mac", "pre-push"):
            shutil.copyfile(TOOLS / script, runner.parent / script)
        runner.write_text(
            "from pathlib import Path\n"
            "import sys\n"
            "if '--check' in sys.argv: sys.exit(0)\n"
            "marker = Path('marker').read_text()\n"
            f"with Path({str(self.log)!r}).open('a') as log:\n"
            "    print(marker, file=log)\n"
            "raise SystemExit(marker == 'fail')\n", encoding="utf-8")
        self.marker = self.repo / "marker"
        self.commit("first")

    def git(self, *args, success=True):
        result = subprocess.run(["git", *args], cwd=self.repo, env=self.env,
                                capture_output=True, text=True, timeout=30)
        self.assertEqual(result.returncode == 0, success, (args, result.stderr))
        return result.stdout.strip()

    def commit(self, value):
        self.marker.write_text(value)
        self.git("add", ".")
        self.git("commit", "-m", value)

    def install(self, success=True):
        result = subprocess.run(["sh", "tools/setup-mac"], cwd=self.repo, env=self.env,
                                capture_output=True, text=True, timeout=30)
        self.assertEqual(result.returncode == 0, success, result.stderr)

    def test_setup_installs_tests_and_can_run_twice(self):
        self.hook.unlink()
        self.install()
        self.install()
        self.assertTrue(os.access(self.hook, os.X_OK))
        self.assertEqual(self.log.read_text().splitlines(), ["first", "first"])
        self.assertEqual(self.git("ls-remote", "origin"), "")
        self.commit("fail")
        self.git("push", "origin", "main", success=False)
        self.assertEqual(self.log.read_text().splitlines()[-1], "fail")
        self.assertEqual(self.git("ls-remote", "origin"), "")

    def test_setup_preserves_existing_hooks(self):
        self.hook.write_text("# existing hook\n")
        self.install(success=False)
        self.assertEqual(self.hook.read_text(), "# existing hook\n")
        self.git("config", "core.hooksPath", "custom-hooks")
        self.install(success=False)
        self.assertFalse((self.repo / "custom-hooks/pre-push").exists())
        self.assertEqual(self.git("config", "core.hooksPath"), "custom-hooks")

    def test_only_committed_files_are_tested(self):
        self.marker.write_text("staged")
        self.git("add", "marker")
        self.marker.write_text("fail")
        self.git("push", "origin", "main")
        self.assertEqual(self.log.read_text().splitlines(), ["first"])
        self.assertEqual(self.marker.read_text(), "fail")
        self.assertEqual(self.git("show", ":marker"), "staged")

    def test_failure_on_another_branch_blocks_the_push(self):
        self.git("checkout", "-b", "other")
        self.commit("fail")
        self.git("checkout", "main")
        self.git("push", "origin", "main", "other", success=False)
        self.assertIn("fail", self.log.read_text().splitlines())
        self.assertEqual(self.git("ls-remote", "origin"), "")

    def test_distinct_tips_run_once_and_deletions_need_no_build(self):
        self.git("branch", "other")
        self.commit("second")
        self.git("tag", "-a", "release", "-m", "release")
        self.git("push", "origin", "other", "main", "refs/tags/release")
        self.assertCountEqual(self.log.read_text().splitlines(), ["first", "second"])
        self.log.write_text("")
        self.git("push", "origin", "--delete", "other")
        self.assertEqual(self.log.read_text(), "")
