"""Regression cases for ownership, schema and image destination boundaries."""

import copy
import os
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import cloudinary_cleanup as cloud
import notion_api
import notion_render
import sync_cleanup as cleanup
import sync_to_notion as sync


def schema(title="Name"):
    return {title: {"type": "title"}, "Sync Key": {"type": "rich_text"}}


class OwnershipTests(unittest.TestCase):
    def test_rich_text_suffixes_and_spaces_cannot_turn_manual_pages_into_duplicates(self):
        def page(page_id, *parts):
            return {"id": page_id, "properties": {"Sync Key": {
                "rich_text": [{"text": {"content": part}} for part in parts]
            }}}

        pages = [page("owned", "daily::", "active"), page("blank", " "),
                 page("manual", "daily::active", " notes"), page("suffix", "daily::active ")]
        with patch.object(cleanup, "notion_api_request", return_value={"results": pages}):
            keyed, unkeyed = cleanup.get_all_notion_sync_keys("token", "db")
        self.assertEqual(keyed["daily::active"], [pages[0]])
        self.assertEqual(unkeyed, [pages[1]])
        plan = cleanup.build_orphan_cleanup_plan(
            keyed, ["daily::active"], unkeyed,
            sync_state={"database_id": "db", "pages": {"daily::active": {"page_id": "owned"}}},
        )
        self.assertEqual(plan.candidates, [])
        self.assertEqual({p["page_id"] for p in plan.protected_pages}, {"manual", "suffix", "blank"})

    def test_no_state_never_authorizes_archiving_an_orphan(self):
        for state in (None, {}, {"pages": {}}):
            with self.subTest(state=state), patch.object(cleanup, "archive_notion_page") as archive:
                result = cleanup.cleanup_orphan_pages(
                    "token", "database", {"daily::unknown": ["unknown"]}, [], sync_state=state
                )
                self.assertEqual(result, {"archived": 0, "failed": 0})
                archive.assert_not_called()

    def test_orphans_require_bound_state_identity_and_unknown_keys_are_protected(self):
        plan = cleanup.build_orphan_cleanup_plan(
            {"daily::active": [{"id": "active"}], "daily::old": [{"id": "owned"}, {"id": "copy"}],
             "daily::unknown": [{"id": "unknown"}], "daily::mismatch": [{"id": "other"}],
             " ": [{"id": "blank"}], "personal note": [{"id": "manual-key"}]},
            ["daily::active"], sync_state={"database_id": "db", "pages": {
                "daily::old": {"page_id": "owned"}, "daily::mismatch": {"page_id": "expected"},
            }},
        )
        self.assertEqual([p["page_id"] for p in plan.candidates], ["owned"])
        self.assertEqual({p["page_id"] for p in plan.protected_pages},
                         {"copy", "unknown", "other", "blank", "manual-key"})
        self.assertEqual(plan.managed_page_count, 2)

    def test_manual_pages_cannot_dilute_cleanup_guard(self):
        pages = {f"daily::{i}": [{"id": f"page-{i}"}] for i in range(6)}
        state = {"pages": {key: {"page_id": values[0]["id"]} for key, values in pages.items()}}
        plan = cleanup.build_orphan_cleanup_plan(pages, ["daily::0", "daily::1"],
                                                [{"id": f"manual-{i}"} for i in range(100)], state)
        allowed, reason = cleanup.assess_orphan_cleanup_safety(plan)
        self.assertFalse(allowed)
        self.assertIn("4/6", reason)
        self.assertAlmostEqual(plan.candidate_ratio, 4 / 6)

    def test_current_managed_duplicate_still_uses_state_canonical_page(self):
        plan = cleanup.build_orphan_cleanup_plan(
            {"daily::active": [{"id": "canonical"}, {"id": "duplicate"}]}, ["daily::active"],
            sync_state={"pages": {"daily::active": {"page_id": "canonical"}}},
        )
        self.assertEqual([p["page_id"] for p in plan.candidates], ["duplicate"])
        self.assertEqual(plan.protected_pages, [])

    def test_unkeyed_page_is_preserved_even_with_large_cleanup_override(self):
        plan = cleanup.build_orphan_cleanup_plan(
            {"daily::active": [{"id": "active"}], "daily::old": [{"id": "old"}]},
            ["daily::active"], [{"id": "manual"}],
            sync_state={"database_id": "database", "pages": {"daily::old": {"page_id": "old"}}},
        )
        self.assertEqual([p["page_id"] for p in plan.candidates], ["old"])
        self.assertEqual([p["page_id"] for p in plan.protected_pages], ["manual"])
        for override in (False, True):
            self.assertTrue(cleanup.assess_orphan_cleanup_safety(plan, override)[0])
        with patch.object(cleanup, "archive_notion_page", return_value=True) as archive:
            cleanup.cleanup_orphan_pages("token", "database", {}, [], plan=plan)
        archive.assert_called_once_with("token", "old", "daily::old")
        with tempfile.TemporaryDirectory() as directory:
            report = Path(directory) / "plan.md"
            cleanup.write_orphan_cleanup_plan_report(str(report), plan, "ready")
            body = report.read_text(encoding="utf-8")
        self.assertIn("Unmanaged Pages Preserved", body)
        self.assertIn("manual", body)


class SchemaTests(unittest.TestCase):
    def test_unrelated_schema_changes_do_not_invalidate_sync_cache(self):
        available = schema()
        expected = notion_render.notion_schema_signature(available)
        available["Unrelated"] = {"type": "number"}
        self.assertEqual(notion_render.notion_schema_signature(available), expected)

    def test_api_preserves_schema_types(self):
        with patch.object(notion_api, "notion_api_request", return_value={"properties": schema()}):
            self.assertEqual(notion_api.get_database_property_names("token", "db"), schema())

    def test_minimal_database_uses_its_actual_title_and_no_optional_properties(self):
        for title in ("Name", "Title", "\uc774\ub984"):
            with self.subTest(title=title):
                props = notion_render.get_page_properties(
                    "2026-12-30-demo.md", "Daily_Logs/2026-12-30-demo.md", "daily::demo",
                    available_properties=schema(title),
                )
                self.assertEqual(set(props), {title, "Sync Key"})

    def test_optional_properties_are_only_sent_when_present(self):
        available = schema()
        available.update({"\ub0a0\uc9dc": {"type": "date"}, "\ub300\ubd84\ub958": {"type": "select"}})
        props = notion_render.get_page_properties(
            "2026-12-30-demo.md", "Subject/Projects/Other/demo.md", "subject::demo",
            available_properties=available, category_path="Projects/Other",
        )
        self.assertEqual(set(props), set(available))
        self.assertEqual(props["\ub300\ubd84\ub958"]["select"]["name"], "Projects")

    def test_invalid_required_or_optional_type_fails_before_remote_write(self):
        for name, kind in (("Sync Key", "select"), ("\ub0a0\uc9dc", "rich_text")):
            available = schema()
            available[name] = {"type": kind}
            with tempfile.TemporaryDirectory() as directory:
                note = Path(directory) / "note.md"
                note.write_text("fictional note", encoding="utf-8")
                with patch.object(sync, "notion_api_request") as api, \
                        patch.object(sync, "markdown_to_notion_blocks") as render:
                    with self.assertRaisesRegex(RuntimeError, "must have type"):
                        sync.create_or_update_notion_page(
                            "token", "db", str(note), "Daily_Logs/note.md",
                            available_properties=available, vault_dir=directory,
                        )
                api.assert_not_called()
                render.assert_not_called()

    def test_title_rename_refreshes_an_unchanged_page_once(self):
        with tempfile.TemporaryDirectory() as directory:
            note = Path(directory) / "note.md"
            note.write_text("fictional note", encoding="utf-8")
            state = {"database_id": "db", "pages": {}}
            with patch.object(sync, "query_existing_page", return_value={"id": "page"}), \
                    patch.object(sync, "replace_page_content_in_place") as replace:
                for title in ("Name", "Renamed", "Renamed"):
                    sync.create_or_update_notion_page(
                        "token", "db", str(note), "Daily_Logs/note.md",
                        available_properties=schema(title), vault_dir=directory, sync_state=state,
                    )
            self.assertEqual(replace.call_count, 2)
            self.assertIn("Renamed", replace.call_args.args[2])


class CloudDestinationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.vault = self.temp.name
        self.image = Path(self.vault) / "example.png"
        self.image.write_bytes(b"\x89PNG\r\n\x1a\nfictional")
        self.cache = {}
        self.config = {"cloud_name": "first", "upload_preset": "preset"}

    def upload(self, path, account, preset):
        return {"url": f"https://res.cloudinary.com/{account}/image/upload/{preset}/image.png",
                "public_id": f"{preset}/image"}

    def test_account_and_preset_switches_are_isolated_and_switching_back_reuses(self):
        configs = [self.config, {**self.config, "cloud_name": "second"},
                   {**self.config, "upload_preset": "other"}, self.config]
        with patch.object(sync, "load_cloudinary_cache", return_value=self.cache), \
                patch.object(sync, "save_cloudinary_cache"), \
                patch.object(sync, "upload_to_cloudinary", side_effect=self.upload) as upload:
            urls = [sync.get_or_upload_cloudinary_image(str(self.image), config, self.vault)
                    for config in configs]
            self.assertEqual(upload.call_count, 3)
            self.assertEqual(urls[0], urls[3])
            self.assertEqual(len(set(urls)), 3)
            digest = sync.get_cached_file_sha1(str(self.image))
            sync.mark_cloudinary_manifest_committed(
                self.vault, [{"status": "ok", "sha1": digest}], configs[1],
            )
        for entry in self.cache.values():
            expected = "committed" if entry["destination"] == configs[1] else "pending"
            self.assertEqual(entry["status"], expected)

    def test_whitespace_config_is_normalized_for_upload_and_cache(self):
        with patch.object(sync, "load_cloudinary_cache", return_value=self.cache), \
                patch.object(sync, "save_cloudinary_cache"), \
                patch.object(sync, "upload_to_cloudinary", side_effect=self.upload) as upload:
            sync.get_or_upload_cloudinary_image(str(self.image), {
                "cloud_name": " first ", "upload_preset": " preset ",
            }, self.vault)
            sync.get_or_upload_cloudinary_image(str(self.image), self.config, self.vault)
        upload.assert_called_once_with(str(self.image.resolve()), "first", "preset")

    def test_legacy_cache_without_destination_is_not_trusted_or_deleted(self):
        digest = sync.get_cached_file_sha1(str(self.image))
        legacy = {"url": "https://res.cloudinary.com/old/image/upload/image.png", "sha1": digest}
        self.cache["sha1:" + digest] = legacy
        with patch.object(sync, "load_cloudinary_cache", return_value=self.cache), \
                patch.object(sync, "save_cloudinary_cache"), \
                patch.object(sync, "upload_to_cloudinary", side_effect=self.upload) as upload:
            result = sync.get_or_upload_cloudinary_image(str(self.image), self.config, self.vault)
        upload.assert_called_once()
        self.assertIn("/first/", result)
        self.assertEqual(self.cache["sha1:" + digest], legacy)

    def test_unexpected_upload_destination_is_not_cached(self):
        with patch.object(sync, "load_cloudinary_cache", return_value=self.cache), \
                patch.object(sync, "save_cloudinary_cache") as save, \
                patch.object(sync, "upload_to_cloudinary", return_value={
                    "url": "https://res.cloudinary.com/other/image/upload/image.png",
                }):
            with self.assertRaisesRegex(sync.CloudinaryUploadError, "unexpected destination"):
                sync.get_or_upload_cloudinary_image(str(self.image), self.config, self.vault)
        self.assertEqual(self.cache, {})
        save.assert_not_called()

    def test_unchanged_notion_page_refreshes_after_image_destination_switch(self):
        note = Path(self.vault) / "note.md"
        note.write_text("![example](example.png)", encoding="utf-8")
        state = {"database_id": "db", "pages": {}}
        with patch.object(sync, "query_existing_page", return_value={"id": "page"}), \
                patch.object(sync, "replace_page_content_in_place") as replace, \
                patch.object(sync, "get_or_upload_cloudinary_image", return_value=self.upload(None, "first", "preset")["url"]), \
                patch.object(sync, "mark_cloudinary_manifest_committed"):
            for account in ("first", "second", "second"):
                sync.create_or_update_notion_page(
                    "token", "db", str(note), "Daily_Logs/note.md",
                    vault_dir=self.vault, available_properties=schema(), sync_state=state,
                    cloudinary_config={**self.config, "cloud_name": account},
                )
        self.assertEqual(replace.call_count, 2)

    def test_cleanup_excludes_foreign_accounts_in_both_auto_and_manual_modes(self):
        cache = {
            "old": {"url": "https://res.cloudinary.com/old/image/upload/same.png",
                    "public_id": "same", "status": "pending", "unused_full_sync_count": 7},
            "old-preset": {"url": "https://res.cloudinary.com/first/image/upload/legacy.png",
                           "public_id": "legacy", "status": "pending", "unused_full_sync_count": 7,
                           "destination": {"cloud_name": "first", "upload_preset": "old"}},
            "current": {"url": "https://res.cloudinary.com/first/image/upload/same.png",
                        "public_id": "same", "status": "committed", "destination": self.config},
        }
        before = copy.deepcopy(cache["old"])
        previous_preset = copy.deepcopy(cache["old-preset"])
        live = {"live_sha1s": set(), "live_filenames": set(), "missing_filenames": set(),
                "live_cloudinary_urls": set(), "markdown_files": 1, "image_refs": 0, "missing_refs": []}
        args = SimpleNamespace(subject_dir="Subject", review_dir="Topic_Reviews", cloudinary_cleanup="auto",
                               cloudinary_cleanup_delete=False, cloudinary_cleanup_limit=0,
                               cloudinary_cleanup_invalidate=False)
        with patch.dict(os.environ, {"CLOUDINARY_CLOUD_NAME": "first", "CLOUDINARY_UPLOAD_PRESET": "preset",
                                     "CLOUDINARY_API_KEY": "key",
                                     "CLOUDINARY_API_SECRET": "secret"}), \
                patch.object(cloud, "load_cache", return_value=cache), \
                patch.object(cloud, "scan_live_images", return_value=live), \
                patch.object(cloud, "save_cache"), patch.object(cloud, "load_env"), \
                patch.object(cloud, "write_report") as report, \
                patch.object(cloud, "destroy_cloudinary_asset", return_value={"result": "ok"}) as destroy:
            self.assertTrue(cleanup.run_cloudinary_cleanup_after_sync(args, self.vault, self.vault, False))
            destroy.assert_not_called()
            self.assertEqual(cache["old"], before)
            self.assertEqual(cache["old-preset"], previous_preset)
            self.assertEqual({group["url"] for group in report.call_args.kwargs["protected"]},
                             {before["url"], previous_preset["url"]})
            with patch.object(sys, "argv", ["cleanup", "--delete"]):
                self.assertEqual(cloud._main_unlocked(self.vault), 0)
            destroy.assert_called_once_with("first", "key", "secret", "same", invalidate=False)
            self.assertEqual(cache["old-preset"], previous_preset)


if __name__ == "__main__":
    unittest.main()
