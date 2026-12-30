"""Tray alerts use the current classification result and never quote private labels."""

from contextlib import redirect_stdout
from io import StringIO
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
import uuid

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import classification_review_dashboard as dashboard
import hierarchical_classifier as hc
import log2topic_gui as gui


class RuleAlertTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        self.vault = self.folder / "Selected"
        self.vault.mkdir()
        self.rules = self.vault / "Classification_Rules.md"
        env = patch.dict(os.environ, LOG2TOPIC_WORKSPACE=str(self.vault), TEMP=tmp.name)
        env.start()
        self.addCleanup(env.stop)
        folder = patch.object(tempfile, "gettempdir", return_value=tmp.name)
        folder.start()
        self.addCleanup(folder.stop)

    def test_line_and_remedy_for_each_kind_of_rule_error(self):
        cases = [
            ("| Notes | Private/Topic | | | | |", "line 2", "Remove /"),
            ("| Notes | Private:Name | | | | |", "line 2", "Remove :"),
            ("| Notes | Private. | | | | |", "line 2", "trailing"),
            ("| Notes | AUX | | | | |", "line 2", "non-reserved"),
            ("| Notes | | Private | | | |", "line 2", "parent"),
            ("| Notes | Private | | | | |\n| | PRIVATE | | | | |", "line 3", "sibling"),
            ("No table", "", "No category rows"),
        ]
        for content, line, cause in cases:
            with self.subTest(cause=cause):
                self.rules.write_text("\n" + content, encoding="utf-8")
                request = "en-" + uuid.uuid4().hex
                with patch.dict(os.environ, LOG2TOPIC_TRAY_REQUEST=request), redirect_stdout(StringIO()) as cli:
                    self.assertEqual(hc.main(["--validate-rules"]), 2)
                self.assertIn("Rule error:", cli.getvalue())
                message = (self.folder / f"Log2Topic-{request}.txt").read_text(encoding="utf-8")
                self.assertIn("Classification_Rules.md", message)
                if line:
                    self.assertIn(line, message)
                else:
                    self.assertNotIn(" line ", message)
                self.assertIn(cause, message)
                self.assertNotIn("Private", message)

    def test_ordinary_cli_invalid_requests_and_valid_rules_leave_no_alert(self):
        self.rules.write_text("| Notes | Private/Topic | | | | |", encoding="utf-8")
        for value in ("", "../path", "ko-wrong", "en-" + "0" * 33):
            with patch.dict(os.environ, LOG2TOPIC_TRAY_REQUEST=value), redirect_stdout(StringIO()):
                self.assertEqual(hc.main(["--validate-rules"]), 2)
        self.rules.write_text("| Notes | Topic | | | | |", encoding="utf-8")
        with patch.dict(os.environ, LOG2TOPIC_TRAY_REQUEST="en-" + uuid.uuid4().hex), redirect_stdout(StringIO()):
            self.assertEqual(hc.main(["--validate-rules"]), 0)
        self.assertFalse(list(self.folder.glob("Log2Topic-*.txt")))

    def test_python_gui_multiple_requests_have_separate_results_and_generic_fallback(self):
        self.rules.write_text("\n| Notes | Private/Topic | | | | |\n| | Bad:Label | | | | |", encoding="utf-8")
        messages = []
        with patch.object(gui, "run_log2topic_subcommand") as launch:
            gui.run_classification("review", True, messages.append)
            gui.run_classification("update", False, messages.append)
            review, update = launch.call_args_list
            self.assertNotEqual(review.kwargs["env"]["LOG2TOPIC_TRAY_REQUEST"],
                                update.kwargs["env"]["LOG2TOPIC_TRAY_REQUEST"])
            with patch.dict(os.environ, review.kwargs["env"]), redirect_stdout(StringIO()):
                self.assertEqual(hc.main(["--validate-rules"]), 2)
            update.kwargs["on_complete"](1)
            review.kwargs["on_complete"](1)
            self.assertIn("update failed", messages[0])
            self.assertIn("2행", messages[1])
            self.assertNotRegex(messages[1], "Private|Bad|3행")
            self.assertFalse(list(self.folder.glob("Log2Topic-*.txt")))
            gui.run_classification("review", False, messages.append)
            launch.call_args.kwargs["on_complete"](0)
            self.assertEqual(len(messages), 2)
            launch.call_args.kwargs["on_complete"](1)
            self.assertIn("Could not open", messages[-1])

    def test_dashboard_edits_do_not_reuse_startup_notification(self):
        with patch.dict(os.environ, LOG2TOPIC_TRAY_REQUEST="ko-" + uuid.uuid4().hex), \
                patch.object(dashboard.subprocess, "run", return_value=subprocess.CompletedProcess([], 0, "", "")) as run:
            dashboard.run_production_classifier(str(self.vault))
            self.assertIn("LOG2TOPIC_TRAY_REQUEST", run.call_args.kwargs["env"])
            dashboard.run_production_classifier(str(self.vault), lock_held_by_parent=True)
            self.assertNotIn("LOG2TOPIC_TRAY_REQUEST", run.call_args.kwargs["env"])
