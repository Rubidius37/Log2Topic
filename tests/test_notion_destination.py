"""Destination-aware Notion state tests; all remote operations are mocked."""

import contextlib
import copy
import io
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from atomic_io import StateFileError
from notion_state import (
    add_cached_url_fallback,
    bind_notion_sync_state,
    load_notion_sync_state,
    save_notion_sync_state,
)
import sync_to_notion as sync


class NotionDestinationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.vault = Path(self.temp.name)
        self.relative = "Daily_Logs/note.md"
        self.path = self.vault / self.relative
        self.path.parent.mkdir()
        self.body = "A fictional unchanged note.\n"
        self.path.write_text(self.body, encoding="utf-8")
        self.key = sync.build_sync_key(self.relative)
        self.old_entry = {
            "url": "https://example.invalid/old-page",
            "page_id": "old-page",
            "content_hash": sync.hash_sync_payload(self.key, self.body),
            "asset_hash": sync.hash_image_asset_manifest([]),
        }

    def state(self, database_id="old-database"):
        value = {"pages": {self.key: copy.deepcopy(self.old_entry)}}
        if database_id is not None:
            value["database_id"] = database_id
        return value

    def upsert(self, state, database_id="new-database"):
        return sync.create_or_update_notion_page(
            "fake-token", database_id, str(self.path), self.relative,
            available_properties={"Sync Key"}, vault_dir=str(self.vault),
            sync_state=state,
        )

    def test_database_switch_creates_page_even_when_content_is_unchanged(self):
        state = self.state()
        with patch.object(sync, "query_existing_page", return_value=None) as query, \
                patch.object(sync, "notion_api_request", return_value={
                    "id": "new-page", "url": "https://example.invalid/new-page",
                }) as api, patch.object(sync, "append_block_chunks"):
            url = self.upsert(state)
        self.assertEqual(url, "https://example.invalid/new-page")
        self.assertEqual(query.call_args.args[1], "new-database")
        self.assertEqual(query.call_args.kwargs["state_entry"], {})
        self.assertEqual(api.call_args.kwargs["data"]["parent"], {"database_id": "new-database"})
        self.assertEqual(state["database_id"], "new-database")
        self.assertEqual(state["pages"][self.key]["page_id"], "new-page")

    def test_same_database_keeps_unchanged_cache_fast_path(self):
        state = self.state()
        with patch.object(sync, "query_existing_page") as query, \
                patch.object(sync, "notion_api_request") as api:
            url = self.upsert(state, "old-database")
        self.assertEqual(url, self.old_entry["url"])
        query.assert_not_called()
        api.assert_not_called()

    def test_legacy_state_requeries_selected_database_then_keeps_new_binding(self):
        state = self.state(database_id=None)
        with patch.object(sync, "query_existing_page", return_value={
            "id": "selected-page", "url": "https://example.invalid/selected-page",
        }) as query, patch.object(sync, "replace_page_content_in_place") as replace:
            first = self.upsert(state)
            second = self.upsert(state)
        self.assertEqual(first, second)
        query.assert_called_once()
        self.assertEqual(query.call_args.kwargs["state_entry"], {})
        self.assertEqual(replace.call_args.args[1], "selected-page")
        self.assertEqual(state["database_id"], "new-database")

    def test_failed_switch_does_not_offer_previous_database_url_as_fallback(self):
        state = self.state()
        with patch.object(sync, "query_existing_page", side_effect=RuntimeError("unavailable")):
            with self.assertRaisesRegex(RuntimeError, "unavailable"):
                self.upsert(state)
        links = {}
        self.assertFalse(add_cached_url_fallback(
            state, self.key, self.relative, links, database_id="new-database"
        ))
        self.assertEqual(links, {})
        save_notion_sync_state(str(self.vault), state)
        self.assertEqual(load_notion_sync_state(str(self.vault)), {
            "database_id": "new-database", "pages": {},
        })

    def test_fallback_itself_checks_destination_before_returning_url(self):
        state = self.state()
        links = {}
        self.assertTrue(add_cached_url_fallback(
            state, self.key, self.relative, links, database_id="old-database"
        ))
        links.clear()
        self.assertFalse(add_cached_url_fallback(
            state, self.key, self.relative, links, database_id="new-database"
        ))
        self.assertEqual(links, {})

    def test_equivalent_database_uuid_formats_preserve_page_cache(self):
        state = self.state("ABCDEF12-3456-7890-ABCD-EF1234567890")
        before = copy.deepcopy(state)
        self.assertFalse(bind_notion_sync_state(state, "abcdef1234567890abcdef1234567890"))
        self.assertEqual(state, before)

    def test_missing_database_id_cannot_discard_cache(self):
        state = self.state()
        before = copy.deepcopy(state)
        with self.assertRaises(StateFileError):
            bind_notion_sync_state(state, " ")
        self.assertEqual(state, before)

    def test_main_binds_before_failed_upload_and_checkpoint(self):
        state = self.state()
        with contextlib.ExitStack() as stack:
            stack.enter_context(patch.object(sys, "argv", ["sync", "--daily-only", "--cloudinary-cleanup", "off"]))
            stack.enter_context(patch.dict(os.environ, {"NOTION_DATABASE_ID": "new-database"}))
            for name, value in {
                "load_env": None,
                "get_required_env": "fake-token",
                "resolve_workspace_dir": str(self.vault),
                "load_notion_sync_state": state,
                "get_database_property_names": {"Sync Key"},
                "select_original_logs": ([self.relative], True),
                "run_cloudinary_cleanup_after_sync": True,
                "write_notion_sync_report": None,
            }.items():
                stack.enter_context(patch.object(sync, name, return_value=value))
            stack.enter_context(patch.object(sync, "create_or_update_notion_page", side_effect=RuntimeError("unavailable")))
            checkpoint = stack.enter_context(patch.object(sync, "save_sync_state_checkpoint", return_value=True))
            with contextlib.redirect_stdout(io.StringIO()):
                result = sync._main_unlocked()
        self.assertEqual(result, 1)
        self.assertEqual(checkpoint.call_args.args[1], {"database_id": "new-database", "pages": {}})

    def test_cloudinary_memory_cache_is_isolated_between_workspaces(self):
        other_vault = self.vault / "OtherVault"
        with patch.object(sync, "_cloudinary_cache", None), \
                patch.object(sync, "_cloudinary_cache_path", None):
            sync.save_cloudinary_cache(str(self.vault), {"first": {"url": "https://example.invalid/a"}})
            sync.save_cloudinary_cache(str(other_vault), {"second": {"url": "https://example.invalid/b"}})
            self.assertEqual(set(sync.load_cloudinary_cache(str(self.vault))), {"first"})
            self.assertEqual(set(sync.load_cloudinary_cache(str(other_vault))), {"second"})
            self.assertEqual(set(sync.load_cloudinary_cache(str(self.vault))), {"first"})

    def test_malformed_other_workspace_cache_cannot_reuse_loaded_cache(self):
        other_vault = self.vault / "OtherVault"
        malformed = Path(sync.cloudinary_cache_filepath(str(other_vault)))
        malformed.parent.mkdir(parents=True)
        malformed.write_text("{broken", encoding="utf-8")
        with patch.object(sync, "_cloudinary_cache", None), \
                patch.object(sync, "_cloudinary_cache_path", None):
            sync.save_cloudinary_cache(str(self.vault), {"first": {"url": "https://example.invalid/a"}})
            for _ in range(2):
                with self.assertRaises(StateFileError):
                    sync.load_cloudinary_cache(str(other_vault))


if __name__ == "__main__":
    unittest.main()
