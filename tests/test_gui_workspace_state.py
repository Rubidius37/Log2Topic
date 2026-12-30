"""GUI state consumers follow the selected vault without sharing review counts."""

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
import log2topic_gui as gui


class GuiWorkspaceStateTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.scripts = self.root / "scripts"
        (self.scripts / ".runtime").mkdir(parents=True)
        (self.root / "Workspace").mkdir()
        (self.root / "Workspace" / "Classification_Rules.md").write_text("rules", encoding="utf-8")
        for patcher in (
            patch.object(gui, "SCRIPT_DIR", str(self.scripts)),
            patch.dict(os.environ, {"LOG2TOPIC_WORKSPACE": ""}),
        ):
            patcher.start()
            self.addCleanup(patcher.stop)

    def write_count(self, state_dir, count):
        state_dir.mkdir(parents=True, exist_ok=True)
        (state_dir / "organizer_metadata.json").write_text(
            json.dumps({"stats": {"needs_review": count}}), encoding="utf-8")

    def test_default_reads_bundled_state_beside_application_scripts(self):
        self.write_count(self.scripts, 3)
        self.assertEqual(gui.current_workspace_path(), str(self.root / "Workspace"))
        self.assertEqual(gui.current_state_path("reports"), str(self.scripts / "reports"))
        self.assertEqual(gui.read_needs_review_count(), 3)

    def test_setting_change_updates_counts_and_report_targets_immediately(self):
        self.write_count(self.scripts, 99)
        for name, count in (("VaultA", 7), ("VaultB", 12)):
            vault = self.root / name
            self.write_count(vault / "scripts", count)
            (self.scripts / ".runtime" / "tray_settings.json").write_text(
                json.dumps({"workspace_path": str(vault)}), encoding="utf-8")
            self.assertEqual(gui.current_workspace_path("Daily_Logs"), str(vault / "Daily_Logs"))
            self.assertEqual(gui.current_state_path("reports"), str(vault / "scripts" / "reports"))
            self.assertEqual(gui.read_needs_review_count(), count)

    def test_environment_override_and_explicit_state_directory_are_preserved(self):
        vault = self.root / "SelectedVault"
        explicit_state = self.root / "ExplicitState"
        self.write_count(vault / "scripts", 5)
        self.write_count(explicit_state, 8)
        with patch.dict(os.environ, {"LOG2TOPIC_WORKSPACE": str(vault)}):
            self.assertEqual(gui.read_needs_review_count(), 5)
            self.assertEqual(gui.read_needs_review_count(str(explicit_state)), 8)


@unittest.skipUnless(os.name == "nt", "Requires the Windows .NET Framework compiler")
class WindowsGuiWorkspaceStateTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        candidates = [Path(os.environ["WINDIR"]) / "Microsoft.NET" / framework /
                      "v4.0.30319" / "csc.exe" for framework in ("Framework64", "Framework")]
        compiler = next((path for path in candidates if path.is_file()), None)
        if compiler is None:
            raise unittest.SkipTest("The .NET Framework C# compiler is unavailable")
        temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(temp.cleanup)
        cls.build_dir = Path(temp.name)
        cls.executable = cls.build_dir / "StatePathHarness.exe"
        harness = cls.build_dir / "StatePathHarness.cs"
        harness.write_text("""using System;
public static class StatePathHarness {
    public static void Main(string[] args) {
        if (args.Length == 3) {
            bool review = args[1] == "review";
            string request = "ko-" + Guid.NewGuid().ToString("N");
            using (var proc = Log2TopicDesktop.TrayApplicationContext.LaunchBatch(
                args[0], review ? "run_classification_review_dashboard.bat" : "run_local.bat",
                "--nopause", true, request)) {
                if (!proc.WaitForExit(20000) || proc.ExitCode == 0) throw new Exception("Expected failure");
            }
            Console.OutputEncoding = new System.Text.UTF8Encoding(false);
            Console.WriteLine(Log2TopicDesktop.TrayApplicationContext.ClassificationFailure(request, review));
            Console.WriteLine(Log2TopicDesktop.TrayApplicationContext.ClassificationFailure(request, review));
            return;
        }
        string workspace = args.Length > 1 ? args[1] : Log2TopicDesktop.WorkspaceBootstrap.ResolvePath(args[0]);
        Console.WriteLine(Log2TopicDesktop.WorkspaceBootstrap.ResolveStatePath(args[0], workspace));
    }
}
""", encoding="utf-8")
        references = ("System.dll", "System.Core.dll", "System.Drawing.dll", "System.Windows.Forms.dll",
                      "System.Web.Extensions.dll", "System.IO.Compression.dll", "System.IO.Compression.FileSystem.dll")
        result = subprocess.run(
            [str(compiler), "/nologo", "/target:exe", "/main:StatePathHarness", f"/out:{cls.executable}",
             *[f"/reference:{name}" for name in references], str(ROOT / "app" / "Log2Topic.cs"), str(harness)],
            capture_output=True, text=True, errors="replace", timeout=30,
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
        if result.returncode:
            raise AssertionError(result.stdout + result.stderr)

    def resolve_state(self, root, workspace=None):
        env = dict(os.environ)
        env.pop("LOG2TOPIC_WORKSPACE", None)
        result = subprocess.run(
            [str(self.executable), str(root), *([str(workspace)] if workspace is not None else [])],
            env=env, capture_output=True, text=True, timeout=10,
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        return result.stdout.strip()

    def test_compiled_desktop_resolves_bundled_external_legacy_and_root_workspace(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            self.assertEqual(self.resolve_state(root, root), str(root / "scripts"))
            bundled = root / "Workspace"
            bundled.mkdir()
            (bundled / "Classification_Rules.md").write_text("rules", encoding="utf-8")
            self.assertEqual(self.resolve_state(root, bundled), str(root / "scripts"))
            self.assertEqual(self.resolve_state(root, root), str(root / "scripts" / "root-workspace"))
            external = root / "ExternalVault"
            self.assertEqual(self.resolve_state(root, external), str(external / "scripts"))

    def test_compiled_tray_receives_current_failure_from_actual_launchers(self):
        with tempfile.TemporaryDirectory() as temp:
            app = Path(temp) / "Test App"
            scripts = app / "scripts"
            scripts.mkdir(parents=True)
            vault = Path(temp) / "Selected Vault"
            vault.mkdir()
            (vault / "Classification_Rules.md").write_text(
                "\n" * 36 + "| Example | Private // Topic | | | | |\n", encoding="utf-8")
            for path in (ROOT / "scripts").glob("*.py"):
                shutil.copy2(path, scripts)
            for filename in ("run_local.bat", "run_classification_review_dashboard.bat"):
                shutil.copy2(ROOT / "scripts" / filename, scripts)
            (scripts / "resolve_python.bat").write_text(
                f'@echo off\nset PYTHON_CMD="{sys.executable}"\nexit /b 0\n', encoding="utf-8")
            for command in ("review", "update"):
                with self.subTest(command=command):
                    result = subprocess.run(
                        [str(self.executable), str(app), command, "failure"],
                        env=dict(os.environ, LOG2TOPIC_WORKSPACE=str(vault), TEMP=temp, TMP=temp),
                        capture_output=True, encoding="utf-8", errors="replace", timeout=30,
                        creationflags=subprocess.CREATE_NO_WINDOW)
                    self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                    first, second = result.stdout.splitlines()[-2:]
                    self.assertIn("Classification_Rules.md 37행", first)
                    self.assertIn("/", first)
                    self.assertNotIn("Private", first)
                    self.assertNotIn("37행", second)
                    self.assertFalse(list(Path(temp).glob("Log2Topic-*.txt")))

    def test_compiled_desktop_reloads_current_selection_from_settings(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            settings = root / "scripts" / ".runtime" / "tray_settings.json"
            settings.parent.mkdir(parents=True)
            for name in ("VaultA", "VaultB"):
                vault = root / name
                settings.write_text(json.dumps({"workspace_path": str(vault)}), encoding="utf-8")
                self.assertEqual(self.resolve_state(root), str(vault / "scripts"))


if __name__ == "__main__":
    unittest.main()
