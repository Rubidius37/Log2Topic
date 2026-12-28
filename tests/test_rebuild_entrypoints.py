"""Exercise rebuild through public launchers with isolated fictional workspaces."""

import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
RULES = """| Level 1 | Level 2 | Level 3 | Level 4 | Level 5 | Keywords |
| --- | --- | --- | --- | --- | --- |
| Projects | Sample | | | | |
"""


class RebuildEntrypointTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix="rebuild-entrypoints-")
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.scripts = self.root / "scripts"
        self.scripts.mkdir()
        for source in (ROOT / "scripts").glob("*.py"):
            shutil.copy2(source, self.scripts)
        for name in ("run_local_rebuild.bat", "run_local_rebuild.sh"):
            shutil.copy2(ROOT / "scripts" / name, self.scripts)
        shutil.copy2(ROOT / "log2topic.py", self.root)
        self.vault = self.root / "Workspace"
        self.daily = self.vault / "Daily_Logs"
        self.daily.mkdir(parents=True)
        (self.vault / "Classification_Rules.md").write_text(RULES, encoding="utf-8")
        self.source = self.daily / "2026-09-01.md"
        self.source.write_bytes(
            b"# Projects\r\n## Sample\r\n"
            b"<!-- research-notes-source-id: aaaaaaaaaaaaaaaa -->\r\n"
            b"Fictional rebuild record.\r\n"
        )
        self.env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
        self.env.pop("LOG2TOPIC_WORKSPACE", None)
        self.env.pop("LOG2TOPIC_LOCK_PARENT_PID", None)

    def snapshot(self):
        return {str(p.relative_to(self.root)): p.read_bytes()
                for p in self.root.rglob("*") if p.is_file() and ".runtime" not in p.parts}

    def run_command(self, command):
        return subprocess.run(command, cwd=self.root, env=self.env, input="",
                              capture_output=True, text=True, encoding="utf-8", timeout=30)

    def run_cli(self, *args):
        return self.run_command([sys.executable, "-B", str(self.root / "log2topic.py"), *args])

    def prepare_backups(self):
        for batch in ("old-a", "old-b"):
            path = self.scripts / "source_id_backups" / "rebuild" / batch / "saved.md"
            path.parent.mkdir(parents=True)
            path.write_text("Keep this old backup.", encoding="utf-8")

    def test_cli_dry_run_preserves_original_outputs_state_and_backup_batches(self):
        result = self.run_cli("update")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.prepare_backups()
        before = self.snapshot()
        for confirmation in ([], ["--yes"], ["-y"]):
            with self.subTest(confirmation=confirmation):
                result = self.run_cli("rebuild", "--dry-run", "--max-backup-batches", "1",
                                      "--nopause", *confirmation)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                self.assertIn("Would rebuild Source ID markers in 1 source files", result.stdout)
                self.assertNotIn("Continue?", result.stdout)
                self.assertEqual(before, self.snapshot())

    def test_cli_real_rebuild_still_replaces_markers_and_keeps_a_backup(self):
        original = self.source.read_bytes()
        result = self.run_cli("rebuild", "--yes", "--no-reviews")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertNotEqual(original, self.source.read_bytes())
        self.assertNotIn(b"aaaaaaaaaaaaaaaa", self.source.read_bytes())
        self.assertIn(b"research-notes-source-id:", self.source.read_bytes())
        self.assertTrue((self.vault / "Subject").is_dir())
        self.assertFalse((self.vault / "Topic_Reviews").exists())
        backups = list((self.scripts / "source_id_backups" / "rebuild").rglob(self.source.name))
        self.assertEqual(len(backups), 1)
        self.assertEqual(backups[0].read_bytes(), original)

    def test_cli_rejects_unknown_rebuild_options_without_modifying_source(self):
        before = self.snapshot()
        result = self.run_cli("rebuild", "--yes", "--dry-rnu")
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
        self.assertIn("unrecognized arguments", result.stderr)
        self.assertEqual(before, self.snapshot())

    def test_dry_run_does_not_seed_empty_workspace(self):
        self.source.unlink()
        before = self.snapshot()
        result = self.run_cli("rebuild", "--dry-run")
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
        self.assertIn("No Markdown files", result.stdout)
        self.assertEqual(before, self.snapshot())
        self.assertFalse((self.vault / "attachments").exists())

    @unittest.skipUnless(os.name == "nt", "Windows batch launcher")
    def test_batch_launcher_forwards_dry_run_and_unknown_options(self):
        (self.scripts / "resolve_python.bat").write_text(
            f'@echo off\nset "PYTHON_CMD="{sys.executable}""\nexit /b 0\n', encoding="utf-8")
        launcher = str(self.scripts / "run_local_rebuild.bat")
        before = self.snapshot()
        result = self.run_command([os.environ.get("COMSPEC", "cmd.exe"), "/d", "/c",
                                   launcher, "--dry-run", "--nopause"])
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("Would rebuild", result.stdout)
        self.assertEqual(before, self.snapshot())
        result = self.run_command([os.environ.get("COMSPEC", "cmd.exe"), "/d", "/c",
                                   launcher, "--yes", "--unsupported", "--nopause"])
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
        self.assertEqual(before, self.snapshot())

    @unittest.skipUnless(os.name == "posix", "POSIX shell launcher")
    def test_public_shell_rebuild_preview_does_not_seed_empty_workspace(self):
        import shlex
        for name in ("Log2Topic.sh", "setup_workspace.sh"):
            shutil.copy2(ROOT / name, self.root)
        (self.scripts / "resolve_python.sh").write_text(
            f"PYTHON_CMD={shlex.quote(sys.executable)}\n", encoding="utf-8", newline="\n")
        self.source.unlink()
        before = self.snapshot()
        result = self.run_command(["sh", "Log2Topic.sh", "rebuild", "--dry-run", "--yes"])
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
        self.assertIn("No Markdown files", result.stdout)
        self.assertEqual(before, self.snapshot())
        self.assertFalse((self.vault / "attachments").exists())

    @unittest.skipUnless(os.name == "posix", "POSIX shell launcher")
    def test_shell_launcher_forwards_dry_run_and_unknown_options(self):
        import shlex
        (self.scripts / "resolve_python.sh").write_text(
            f"PYTHON_CMD={shlex.quote(sys.executable)}\n", encoding="utf-8", newline="\n")
        launcher = str(self.scripts / "run_local_rebuild.sh")
        before = self.snapshot()
        result = self.run_command(["sh", launcher, "--dry-run", "--nopause"])
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("Would rebuild", result.stdout)
        self.assertEqual(before, self.snapshot())
        result = self.run_command(["sh", launcher, "--yes", "--unsupported", "--nopause"])
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
        self.assertEqual(before, self.snapshot())


if __name__ == "__main__":
    unittest.main()
