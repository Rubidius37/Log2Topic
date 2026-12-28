"""Only active Source IDs identify editable dashboard source units."""

import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from classification_review_dashboard import (
    ReviewError, apply_manual_categories, locate_source_unit,
)
from hierarchical_classifier import (
    METADATA_SCHEMA_VERSION, make_source_anchor, parse_markdown_into_units,
    parse_rules_from_markdown, source_id_comment, source_unit_fingerprint,
)


RULES = """| Level 1 | Level 2 | Level 3 | Level 4 | Level 5 | Keywords |
| --- | --- | --- | --- | --- | --- |
| Projects | First | | | | |
| | Second | | | | |
"""
SOURCE_ID = "abcdef1234567890"
OTHER_ID = "1234567890abcdef"


class DashboardSourceMarkerTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.vault = Path(temp.name)
        self.source = self.vault / "Daily_Logs" / "2026-09-01.md"
        self.source.parent.mkdir()
        self.rules = self.vault / "Classification_Rules.md"
        self.rules.write_text(RULES, encoding="utf-8")
        self.tree = parse_rules_from_markdown(str(self.rules))
        self.metadata = self.vault / "metadata.json"

    def prepare(self, example, active_marker=True):
        marker = source_id_comment(SOURCE_ID) + "\n" if active_marker else ""
        content = (
            "# Projects\n## First\n" + marker + "First record.\n\n"
            "## Second\n" + source_id_comment(OTHER_ID) + "\n"
            "Reference example:\n" + example + "\n"
        )
        self.source.write_text(content, encoding="utf-8")
        _, units = parse_markdown_into_units(str(self.source), self.tree)
        unit = next(value for value in units if value.title == "First")
        relative = self.source.relative_to(self.vault).as_posix()
        entry = {
            "source_path": relative,
            "source_anchor": make_source_anchor(relative, unit),
            "source_heading": unit.title,
            "source_heading_path": list(unit.heading_path),
            "source_fingerprint": source_unit_fingerprint(unit),
        }
        self.metadata.write_text(json.dumps({
            "schema_version": METADATA_SCHEMA_VERSION,
            "entries": {SOURCE_ID: entry},
        }), encoding="utf-8")
        return content, unit, entry

    def test_fenced_and_quoted_examples_do_not_create_duplicate_ids(self):
        marker = source_id_comment(SOURCE_ID.upper())
        for example in (
            f"```html\n{marker}\n```",
            f"~~~html\n{marker}\n~~~",
            f"> {marker}",
            f"  > {marker}",
        ):
            with self.subTest(example=example):
                _, expected, entry = self.prepare(example)
                *_, found = locate_source_unit(str(self.vault), self.tree, SOURCE_ID, entry)
                self.assertEqual(found.start_line, expected.start_line)
                self.assertEqual(found.title, "First")

    def test_example_only_marker_does_not_override_metadata_anchor(self):
        example = f"```html\n{source_id_comment(SOURCE_ID)}\n```"
        _, expected, entry = self.prepare(example, active_marker=False)
        *_, found = locate_source_unit(str(self.vault), self.tree, SOURCE_ID, entry)
        self.assertEqual(found.start_line, expected.start_line)
        self.assertEqual(found.title, "First")

    def test_real_duplicate_ids_still_reject_edit_without_modifying_source(self):
        original, unit, _ = self.prepare(source_id_comment(SOURCE_ID))
        with self.assertRaises(ReviewError) as raised:
            apply_manual_categories(
                SOURCE_ID, [["Projects", "Second"]], source_unit_fingerprint(unit),
                str(self.vault), str(self.metadata), str(self.rules), str(self.vault / "backups"),
            )
        self.assertEqual(raised.exception.status, 409)
        self.assertEqual(self.source.read_text(encoding="utf-8"), original)
        self.assertFalse((self.vault / "backups").exists())

    def test_manual_edit_preserves_fenced_and_quoted_examples_and_backup(self):
        marker = source_id_comment(SOURCE_ID)
        example = f"```html\n{marker}\n```\n> {marker}"
        original, unit, _ = self.prepare(example)
        result = apply_manual_categories(
            SOURCE_ID, [["Projects", "Second"]], source_unit_fingerprint(unit),
            str(self.vault), str(self.metadata), str(self.rules), str(self.vault / "backups"),
        )
        expected = original.replace(
            marker + "\nFirst record.",
            marker + "\nCategory: Projects/Second\nFirst record.",
            1,
        )
        self.assertTrue(result["changed"])
        self.assertEqual(self.source.read_text(encoding="utf-8"), expected)
        self.assertEqual((self.vault / result["backup_path"]).read_text(encoding="utf-8"), original)


if __name__ == "__main__":
    unittest.main()
