"""Synthetic regressions for ownership, BOM sources, and literal Markdown."""

import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from document_utils import AUTO_GENERATED_REVIEW, AUTO_GENERATED_SUBJECT, transform_markdown_prose
from review_content import extract_review_blocks
from review_renderer import _save_reviews
from hierarchical_classifier import render_source_id_markers
from hierarchical_classifier import rewrite_image_links_for_generated_document
from review_renderer import _rewrite_local_links


class CoreReviewRegressions(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.scripts = self.root / "scripts"
        self.scripts.mkdir()
        for script in (ROOT / "scripts").glob("*.py"):
            shutil.copy2(script, self.scripts)
        self.vault = self.root / "Workspace"
        self.daily = self.vault / "Daily_Logs"
        self.daily.mkdir(parents=True)
        (self.vault / "Classification_Rules.md").write_text(
            "| Level 1 | Level 2 | Level 3 | Level 4 | Level 5 | Keywords |\n"
            "| --- | --- | --- | --- | --- | --- |\n"
            "| Projects | Sample | | | | |\n", encoding="utf-8",
        )
        self.source = self.daily / "2026-12-30.md"
        self.source.write_text("# Projects\n## Sample\nA fictional record.\n", encoding="utf-8")
        self.env = dict(os.environ, LOG2TOPIC_LANGUAGE="en", PYTHONDONTWRITEBYTECODE="1")
        self.env.pop("LOG2TOPIC_WORKSPACE", None)

    def classify(self, *extra):
        return subprocess.run(
            [sys.executable, "-B", str(self.scripts / "hierarchical_classifier.py"),
             "--production", "--output-dir", "Subject", "--review-dir", "Topic_Reviews",
             "--metadata-file", "organizer_metadata.json", *extra],
            env=self.env, capture_output=True, encoding="utf-8", timeout=30,
        )

    def output_snapshot(self):
        return {str(p.relative_to(self.vault)): p.read_bytes()
                for folder in ("Subject", "Topic_Reviews")
                for p in (self.vault / folder).rglob("*") if p.is_file()}

    def test_subject_and_review_collisions_preserve_entire_generated_batch(self):
        paths = ["Subject/Projects/Sample/2026-12-30 - Sample.md",
                 "Topic_Reviews/Projects/Sample/[Review] Sample.md"]
        for relative in paths:
            with self.subTest(relative=relative):
                collision = self.vault / relative
                collision.parent.mkdir(parents=True, exist_ok=True)
                collision.write_text("User content with no generated marker.\n", encoding="utf-8")
                stale = self.vault / "Subject/stale.md"
                stale.parent.mkdir(parents=True, exist_ok=True)
                stale.write_text(AUTO_GENERATED_SUBJECT + "\nKeep until a successful run.\n", encoding="utf-8")
                before = self.output_snapshot()
                original = self.source.read_bytes()
                result = self.classify()
                self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
                self.assertIn("unmanaged file", result.stdout)
                self.assertEqual(self.output_snapshot(), before)
                self.assertEqual(self.source.read_bytes(), original)
                self.assertFalse((self.scripts / "source_id_backups").exists())
                self.assertFalse((self.scripts / "organizer_metadata.json").exists())
                collision.unlink()

    def test_rebuild_collision_leaves_existing_ids_metadata_and_backups_untouched(self):
        result = self.classify()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        collision = next((self.vault / "Topic_Reviews").rglob("*.md"))
        collision.write_bytes(b"User review")
        original = self.source.read_bytes()
        meta = self.scripts / "organizer_metadata.json"
        saved_metadata = meta.read_bytes()
        before = self.output_snapshot()
        result = self.classify("--rebuild-source-ids")
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
        self.assertIn("unmanaged file", result.stdout)
        self.assertEqual(self.source.read_bytes(), original)
        self.assertEqual(meta.read_bytes(), saved_metadata)
        self.assertEqual(self.output_snapshot(), before)
        self.assertFalse((self.scripts / "source_id_backups/rebuild").exists())

    def test_file_blocking_review_subdirectory_stops_before_writes(self):
        collision = self.vault / "Topic_Reviews/Projects"
        collision.parent.mkdir()
        collision.write_bytes(b"user file")
        original = self.source.read_bytes()
        result = self.classify()
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
        self.assertIn("parent is not a directory", result.stdout)
        self.assertEqual(collision.read_bytes(), b"user file")
        self.assertEqual(self.source.read_bytes(), original)
        self.assertFalse((self.vault / "Subject").exists())

    def test_unrelated_non_utf8_document_is_preserved_during_cleanup(self):
        note = self.vault / "Subject/note.md"
        note.parent.mkdir()
        note.write_bytes(b"manual \xff text")
        result = self.classify()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(note.read_bytes(), b"manual \xff text")

    def test_standalone_review_writer_preflights_all_ownership_before_writing(self):
        relative = "Topic_Reviews/manual.md"
        collision = self.vault / relative
        collision.parent.mkdir()
        collision.write_bytes(b"Manual document")
        before = self.output_snapshot()
        with self.assertRaisesRegex(ValueError, "unmanaged file"):
            _save_reviews(str(self.vault), "Topic_Reviews", {
                "Topic_Reviews/new.md": AUTO_GENERATED_REVIEW + "\nNew",
                relative: AUTO_GENERATED_REVIEW + "\nReplace",
            })
        self.assertEqual(before, self.output_snapshot())

    def test_bom_source_classifies_and_preserves_bom_crlf_through_rebuild(self):
        for preamble in ("", "---\r\ndate: 2026-12-30\r\n---\r\n"):
            with self.subTest(frontmatter=bool(preamble)):
                body = preamble + "# Projects\r\n## Sample\r\nA fictional record.\r\n"
                self.source.write_bytes(b"\xef\xbb\xbf" + body.encode("utf-8"))
                for extra in ((), (), ("--rebuild-source-ids",)):
                    result = self.classify(*extra)
                    self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                    raw = self.source.read_bytes()
                    self.assertTrue(raw.startswith(b"\xef\xbb\xbf" + preamble.encode("utf-8") + b"# Projects"))
                    self.assertEqual(raw.count(b"\xef\xbb\xbf"), 1)
                    self.assertNotIn(b"\n", raw.replace(b"\r\n", b""))
                    meta = json.loads((self.scripts / "organizer_metadata.json").read_text(encoding="utf-8"))
                    self.assertEqual(meta["stats"]["needs_review"], 0)
                    self.assertEqual([e["primary_category"] for e in meta["entries"].values()], [["Projects", "Sample"]])
                    self.assertNotIn("\ufeff", next((self.vault / "Subject").rglob("*.md")).read_text(encoding="utf-8"))

    def test_markdown_literals_do_not_resolve_or_count_as_images(self):
        literal = (
            "Use `![sample](missing.png)` and ``![sample](missing.png) `tick` ``.\n"
            "\nMultiline `![sample](missing.png)\n![sample](missing.png)` example.\n"
            "\n> ```markdown\n> ![sample](missing.png)\n> ```\n"
            "\n> > ~~~markdown\n> > ![sample](missing.png)\n> > ~~~\n"
        )
        self.source.write_text("# Projects\n## Sample\n" + literal, encoding="utf-8")
        result = self.classify()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        subject = next((self.vault / "Subject").rglob("*.md")).read_text(encoding="utf-8")
        self.assertIn(literal.rstrip(), subject)
        review = (self.vault / "Topic_Reviews/Projects/Sample/[Review] Sample.md").read_text(encoding="utf-8")
        self.assertIn("`![sample](missing.png)`", review)
        self.assertIn("> ![sample](missing.png)", review)
        self.assertTrue(all(not block.images for block in extract_review_blocks(literal, "source.md", "a" * 16)))

    def test_bom_at_first_heading_and_document_root_stays_at_byte_zero(self):
        updated, count, headings, roots, _ = render_source_id_markers(
            "\ufeff# Projects\r\nBody\r\n", [(1, "a" * 16)],
        )
        self.assertTrue(updated.startswith("\ufeff# Projects\r\n<!-- research-notes-source-id:"))
        self.assertEqual((count, headings, roots), (1, 1, 0))
        preamble = "\ufeff---\ndate: 2026-12-30\n---\n"
        updated, count, headings, roots, _ = render_source_id_markers(preamble + "Body\n", [(1, "b" * 16)])
        self.assertTrue(updated.startswith(preamble + "<!-- research-notes-source-id:"))
        self.assertEqual((count, headings, roots), (1, 0, 1))

    def test_readonly_bom_classification_preserves_source_bytes(self):
        original = b"\xef\xbb\xbf# Projects\r\n## Sample\r\nA record.\r\n"
        self.source.write_bytes(original)
        result = self.classify("--no-persist-source-ids")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(self.source.read_bytes(), original)
        self.assertIn("Needs review: 0", result.stdout)

    def test_real_missing_image_still_fails_closed(self):
        self.source.write_text("# Projects\n## Sample\n![sample](missing.png)\n", encoding="utf-8")
        result = self.classify()
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
        self.assertIn("Local image was not found", result.stdout)

    def test_multiline_code_with_an_image_on_its_own_line_stays_one_paragraph(self):
        example = "Example `start\n![fake](missing.png)\nend` of example."
        blocks = extract_review_blocks(example, "note.md", "a" * 16)
        self.assertEqual([(block.kind, block.images) for block in blocks], [("paragraph", ())])
        self.source.write_text("# Projects\n## Sample\n" + example + "\n", encoding="utf-8")
        result = self.classify()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        review = self.vault / "Topic_Reviews/Projects/Sample/[Review] Sample.md"
        self.assertIn(example, review.read_text(encoding="utf-8"))

    def test_unclosed_quote_fence_does_not_hide_real_image_after_quote(self):
        body = "> ```md\n> ![example](fake.png)\n\n![real](missing.png)\n"
        self.source.write_text("# Projects\n## Sample\n" + body, encoding="utf-8")
        result = self.classify()
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
        self.assertIn("missing.png", result.stdout)
        self.assertNotIn(": fake.png", result.stdout)

    def test_link_with_code_label_rebases_in_both_outputs(self):
        target = self.vault / "guide.md"
        target.write_text("# Guide\n", encoding="utf-8")
        body = "[`Guide`](../guide.md) and `![sample](fake.png)`"
        expected = "[`Guide`](../../guide.md) and `![sample](fake.png)`"
        self.assertEqual(rewrite_image_links_for_generated_document(
            body, str(self.source), "Subject/Projects/note.md", str(self.vault)), expected)
        self.assertEqual(_rewrite_local_links(
            body, {"source_path": "Daily_Logs/2026-12-30.md"},
            "Topic_Reviews/Projects/review.md", str(self.vault)), expected)

    def test_foreign_generator_signature_is_not_owned(self):
        target = self.vault / "Topic_Reviews/manual.md"
        target.parent.mkdir()
        original = "<!-- AUTO-GENERATED: AnotherTool hierarchical review. -->\nForeign content."
        target.write_text(original, encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "unmanaged file"):
            _save_reviews(str(self.vault), "Topic_Reviews", {
                "Topic_Reviews/manual.md": AUTO_GENERATED_REVIEW + "\nReplacement",
            })
        self.assertEqual(target.read_text(encoding="utf-8"), original)

    def test_prose_transform_keeps_literals_and_transforms_real_syntax(self):
        source = "`target` target\n> ```md\n> target\n> ```\ntarget"
        self.assertEqual(transform_markdown_prose(source, lambda text: text.replace("target", "changed")),
                         "`target` changed\n> ```md\n> target\n> ```\nchanged")
        self.assertEqual(transform_markdown_prose("`unclosed target", lambda text: text.replace("target", "changed")),
                         "`unclosed changed")
        self.assertEqual(transform_markdown_prose("`open\n\ntarget`", lambda text: text.replace("target", "changed")),
                         "`open\n\nchanged`")
        self.assertEqual(transform_markdown_prose(r"\\`target` target", lambda text: text.replace("target", "changed")),
                         r"\\`target` changed")


if __name__ == "__main__":
    unittest.main()
