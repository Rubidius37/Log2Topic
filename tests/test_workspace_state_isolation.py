"""Workspace switching must not share metadata, backups, or cleanup state."""

import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import classification_review_dashboard as dashboard
import cloudinary_cleanup
import sync_to_notion
from process_lock import VaultProcessLock
from workspace_paths import resolve_workspace_state_dir

RULES = """| Level 1 | Level 2 | Level 3 | Level 4 | Level 5 | Keywords |
| --- | --- | --- | --- | --- | --- |
| Projects | Sample | | | | |
"""


class WorkspaceStateIsolationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve()
        self.app = self.root / "app"
        self.scripts = self.app / "scripts"
        self.scripts.mkdir(parents=True)
        for source in (ROOT / "scripts").glob("*.py"):
            shutil.copy2(source, self.scripts)
        self.bundled = self.make_vault(self.app / "Workspace", "c" * 16)
        self.a = self.make_vault(self.root / "VaultA", "a" * 16)
        self.b = self.make_vault(self.root / "VaultB", "b" * 16)
        self.env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
        self.env.pop("LOG2TOPIC_WORKSPACE", None)

    def make_vault(self, path, source_id):
        (path / "Daily_Logs").mkdir(parents=True)
        (path / "Classification_Rules.md").write_text(RULES, encoding="utf-8")
        (path / "Daily_Logs" / "2026-09-01.md").write_text(
            f"# Projects\n## Sample\n<!-- research-notes-source-id: {source_id} -->\n"
            f"Fictional record for {path.name}.\n", encoding="utf-8")
        return path

    def command(self):
        return [sys.executable, "-B", str(self.scripts / "hierarchical_classifier.py"),
                "--production", "--output-dir", "Subject", "--review-dir", "Topic_Reviews",
                "--metadata-file", "organizer_metadata.json"]

    def test_state_location_does_not_depend_on_current_selection(self):
        runtime = self.scripts / ".runtime"
        runtime.mkdir()
        (runtime / "tray_settings.json").write_text(json.dumps({"workspace_path": str(self.b)}))
        with patch.dict(os.environ, {"LOG2TOPIC_WORKSPACE": str(self.a)}):
            self.assertEqual(resolve_workspace_state_dir(self.scripts, self.a), str(self.a / "scripts"))
            self.assertEqual(resolve_workspace_state_dir(self.scripts, self.b), str(self.b / "scripts"))
            self.assertEqual(resolve_workspace_state_dir(self.scripts, self.bundled), str(self.scripts))
            self.assertEqual(resolve_workspace_state_dir(self.scripts, self.app),
                             str(self.scripts / "root-workspace"))
        (self.bundled / "Classification_Rules.md").unlink()
        self.assertEqual(resolve_workspace_state_dir(self.scripts, self.app), str(self.scripts))

    def test_parallel_vault_updates_preserve_independent_metadata_and_reports(self):
        # Old shared state may belong to another workspace and must not be imported.
        shared = self.scripts / "organizer_metadata.json"
        shared.write_text("{invalid legacy state", encoding="utf-8")
        processes = []
        try:
            for vault in (self.a, self.b):
                processes.append(subprocess.Popen(self.command(),
                    env=dict(self.env, LOG2TOPIC_WORKSPACE=str(vault)),
                    stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8"))
            for process in processes:
                out, err = process.communicate(timeout=30)
                self.assertEqual(process.returncode, 0, out + err)
        finally:
            for process in processes:
                if process.poll() is None:
                    process.kill()
                    process.communicate()
        self.assertEqual(shared.read_text(encoding="utf-8"), "{invalid legacy state")
        for vault, expected in ((self.a, "a" * 16), (self.b, "b" * 16)):
            state = vault / "scripts"
            metadata = json.loads((state / "organizer_metadata.json").read_text(encoding="utf-8"))
            self.assertEqual(set(metadata["entries"]), {expected})
            self.assertTrue((state / "reports" / "hierarchical_classification_report.md").is_file())
            self.assertTrue(list((vault / "Subject").rglob("*.md")))
        # Each lock protects precisely that workspace's state.
        with VaultProcessLock(str(self.a), "test-a"), VaultProcessLock(str(self.b), "test-b"):
            pass

    def test_rebuild_backups_stay_in_selected_workspace(self):
        source = self.a / "Daily_Logs" / "2026-09-01.md"
        original = source.read_bytes()
        result = subprocess.run(self.command() + ["--rebuild-source-ids"],
            env=dict(self.env, LOG2TOPIC_WORKSPACE=str(self.a)),
            capture_output=True, text=True, encoding="utf-8", timeout=30)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        backups = list((self.a / "scripts" / "source_id_backups" / "rebuild").rglob(source.name))
        self.assertEqual(len(backups), 1)
        self.assertEqual(backups[0].read_bytes(), original)
        self.assertFalse((self.scripts / "source_id_backups").exists())

    def test_open_dashboard_rebuild_keeps_its_vault_after_settings_change(self):
        runtime = self.scripts / ".runtime"
        runtime.mkdir()
        (runtime / "tray_settings.json").write_text(json.dumps({"workspace_path": str(self.b)}))
        b_original = (self.b / "Daily_Logs" / "2026-09-01.md").read_bytes()
        with patch.object(dashboard, "SCRIPT_DIR", str(self.scripts)), patch.dict(
            os.environ, {"LOG2TOPIC_WORKSPACE": str(self.b), "PYTHONDONTWRITEBYTECODE": "1"}
        ):
            result = dashboard.run_production_classifier(str(self.a))
        self.assertTrue(result["ok"], result["output"])
        self.assertTrue((self.a / "scripts" / "organizer_metadata.json").is_file())
        self.assertFalse((self.b / "scripts" / "organizer_metadata.json").exists())
        self.assertEqual((self.b / "Daily_Logs" / "2026-09-01.md").read_bytes(), b_original)

    def test_dashboard_constants_follow_selected_workspace(self):
        code = ("import classification_review_dashboard as d, json; "
                "print(json.dumps([d.METADATA_PATH, d.BACKUP_DIR]))")
        env = dict(self.env, LOG2TOPIC_WORKSPACE=str(self.a), PYTHONPATH=str(self.scripts))
        result = subprocess.run([sys.executable, "-B", "-c", code], env=env,
            capture_output=True, text=True, encoding="utf-8", timeout=15)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(json.loads(result.stdout), [
            str(self.a / "scripts" / "organizer_metadata.json"),
            str(self.a / "scripts" / "source_id_backups" / "classification_review")])

    def test_standalone_cleanup_reads_only_selected_vault_cache(self):
        state = self.a / "scripts"
        state.mkdir()
        (state / "cloudinary_cache.json").write_text("{}", encoding="utf-8")
        shared = self.scripts / "cloudinary_cache.json"
        shared.write_text("invalid unrelated cache", encoding="utf-8")
        with patch.object(cloudinary_cleanup, "__file__", str(self.scripts / "cloudinary_cleanup.py")), \
             patch.dict(os.environ, {"LOG2TOPIC_WORKSPACE": str(self.a)}), \
             patch.object(sys, "argv", ["cloudinary_cleanup.py"]):
            self.assertEqual(cloudinary_cleanup._main_unlocked(), 0)
        self.assertTrue((state / "reports" / "cloudinary_cleanup_report.md").is_file())
        self.assertEqual(shared.read_text(encoding="utf-8"), "invalid unrelated cache")

    def test_notion_checkpoints_and_reports_use_external_workspace_state(self):
        shared = self.scripts / "notion_sync_state.json"
        shared.write_text("invalid unrelated state", encoding="utf-8")
        state = self.a / "scripts"
        env = {"LOG2TOPIC_WORKSPACE": str(self.a), "NOTION_TOKEN": "fake-token",
               "NOTION_DATABASE_ID": "fake-db", "CLOUDINARY_CLOUD_NAME": "",
               "CLOUDINARY_UPLOAD_PRESET": ""}
        with patch.object(sync_to_notion, "__file__", str(self.scripts / "sync_to_notion.py")), \
             patch.dict(os.environ, env), \
             patch.object(sys, "argv", ["sync_to_notion.py", "--daily-only", "--all-daily"]), \
             patch.object(sync_to_notion, "load_env") as load_env, \
             patch.object(sync_to_notion, "get_database_property_names", return_value={"Sync Key"}), \
             patch.object(sync_to_notion, "create_or_update_notion_page",
                          return_value="https://example.test/new-page") as upload, \
             patch.object(sync_to_notion, "notion_api_request", side_effect=AssertionError("network")):
            self.assertEqual(sync_to_notion._main_unlocked(), 0)
        load_env.assert_called_once_with(str(self.scripts / ".env"))
        self.assertEqual(upload.call_args.kwargs["vault_dir"], str(self.a))
        checkpoint = json.loads((state / "notion_sync_state.json").read_text(encoding="utf-8"))
        self.assertEqual(checkpoint["database_id"], "fake-db")
        self.assertTrue((state / "reports" / "notion_sync_report.md").is_file())
        self.assertEqual(shared.read_text(encoding="utf-8"), "invalid unrelated state")


if __name__ == "__main__":
    unittest.main()
