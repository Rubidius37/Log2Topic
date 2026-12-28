"""A settings change after lock acquisition cannot redirect the protected work."""

from contextlib import contextmanager
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import cloudinary_cleanup
import hierarchical_classifier
import sync_to_notion
from process_lock import VaultProcessLock


RULES = """| Level 1 | Level 2 | Level 3 | Level 4 | Level 5 | Keywords |
| --- | --- | --- | --- | --- | --- |
| Projects | Sample | | | | |
"""


class LockedWorkspaceSelectionTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.scripts = self.root / "Application" / "scripts"
        self.settings = self.scripts / ".runtime" / "tray_settings.json"
        self.settings.parent.mkdir(parents=True)
        self.vault_a = self.make_vault("VaultA", "a" * 16)
        self.vault_b = self.make_vault("VaultB", "b" * 16)
        self.settings.write_text(json.dumps({"workspace_path": str(self.vault_a)}), encoding="utf-8")
        self.b_before = self.snapshot(self.vault_b)

    def make_vault(self, name, source_id):
        vault = self.root / name
        (vault / "Daily_Logs").mkdir(parents=True)
        (vault / "Classification_Rules.md").write_text(RULES, encoding="utf-8")
        (vault / "Daily_Logs" / "2026-09-01.md").write_text(
            "# Projects\n## Sample\n"
            f"<!-- research-notes-source-id: {source_id} -->\n"
            f"Fictional record from {name}.\n", encoding="utf-8")
        return vault

    @staticmethod
    def snapshot(root):
        return {str(path.relative_to(root)): path.read_bytes() for path in root.rglob("*") if path.is_file()}

    @contextmanager
    def switch_settings_after_lock(self, module):
        settings = self.settings
        vault_b = self.vault_b

        class SwitchingLock(VaultProcessLock):
            def __enter__(self):
                result = super().__enter__()
                settings.write_text(json.dumps({"workspace_path": str(vault_b)}), encoding="utf-8")
                return result

        with patch.object(module, "__file__", str(self.scripts / Path(module.__file__).name)), \
                patch.object(module, "VaultProcessLock", SwitchingLock), \
                patch.object(module, "lock_is_delegated_by_parent", return_value=False), \
                patch.dict(os.environ, {"LOG2TOPIC_WORKSPACE": ""}):
            yield
        self.assertEqual(json.loads(settings.read_text(encoding="utf-8"))["workspace_path"], str(vault_b))
        self.assertEqual(self.snapshot(vault_b), self.b_before)
        self.assertTrue((self.vault_a / "scripts" / ".runtime" / "automation.lock").exists())

    def test_classifier_writes_metadata_and_subjects_only_for_locked_workspace(self):
        with self.switch_settings_after_lock(hierarchical_classifier):
            result = hierarchical_classifier.main([
                "--production", "--output-dir", "Subject", "--review-dir", "Topic_Reviews",
                "--metadata-file", "organizer_metadata.json",
            ])
        self.assertEqual(result, 0)
        state = self.vault_a / "scripts" / "organizer_metadata.json"
        self.assertEqual(set(json.loads(state.read_text(encoding="utf-8"))["entries"]), {"a" * 16})
        self.assertTrue(list((self.vault_a / "Subject").rglob("*.md")))

    def test_notion_reads_and_checkpoints_only_the_locked_workspace(self):
        with self.switch_settings_after_lock(sync_to_notion), \
                patch.dict(os.environ, {"NOTION_TOKEN": "fake-token", "NOTION_DATABASE_ID": "fake-db",
                                       "CLOUDINARY_CLOUD_NAME": "", "CLOUDINARY_UPLOAD_PRESET": ""}), \
                patch.object(sys, "argv", ["sync_to_notion.py", "--daily-only", "--all-daily"]), \
                patch.object(sync_to_notion, "load_env"), \
                patch.object(sync_to_notion, "get_database_property_names", return_value={"Sync Key"}), \
                patch.object(sync_to_notion, "create_or_update_notion_page",
                             return_value="https://example.test/locked-page") as upload, \
                patch.object(sync_to_notion, "notion_api_request", side_effect=AssertionError("network")):
            result = sync_to_notion.main()
        self.assertEqual(result, 0)
        self.assertEqual(upload.call_args.kwargs["vault_dir"], str(self.vault_a))
        self.assertTrue((self.vault_a / "scripts" / "notion_sync_state.json").exists())
        self.assertTrue((self.vault_a / "scripts" / "reports" / "notion_sync_report.md").exists())

    def test_cloudinary_cleanup_scans_and_reports_only_the_locked_workspace(self):
        with self.switch_settings_after_lock(cloudinary_cleanup), \
                patch.object(sys, "argv", ["cloudinary_cleanup.py"]), \
                patch.object(cloudinary_cleanup, "load_env"), \
                patch.object(cloudinary_cleanup, "scan_live_images",
                             wraps=cloudinary_cleanup.scan_live_images) as scan:
            result = cloudinary_cleanup.main()
        self.assertEqual(result, 0)
        self.assertEqual(scan.call_args.args[0], str(self.vault_a))
        self.assertTrue((self.vault_a / "scripts" / "reports" / "cloudinary_cleanup_report.md").exists())


if __name__ == "__main__":
    unittest.main()
