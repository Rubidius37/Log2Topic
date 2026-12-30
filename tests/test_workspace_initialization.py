"""Workspace initialization preserves rules and handles native argument paths."""

from datetime import datetime
import contextlib
import io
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
import workspace_paths as workspace
import configure_automation as automation


class WorkspaceInitializationTests(unittest.TestCase):
    def test_same_timestamp_replacements_preserve_every_original(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            rules = root / "Classification_Rules.md"
            rules.write_text("original user rules", encoding="utf-8")
            with patch.object(workspace, "datetime") as clock:
                clock.now.return_value = datetime(2026, 1, 1)
                workspace.ensure_workspace_initialized(root, "simple")
                simple = rules.read_text(encoding="utf-8")
                workspace.ensure_workspace_initialized(root, "research")
            backups = list((root / "scripts/source_id_backups/rule_templates").glob("*/*.md"))
            self.assertEqual(len(backups), 2)
            self.assertEqual({p.read_text(encoding="utf-8") for p in backups},
                             {"original user rules", simple})

    def test_invalid_template_does_not_truncate_rules(self):
        with tempfile.TemporaryDirectory() as directory:
            rules = Path(directory) / "Classification_Rules.md"
            rules.write_text("original user rules", encoding="utf-8")
            with self.assertRaises(ValueError):
                workspace.ensure_workspace_initialized(directory, "invalid")
            self.assertEqual(rules.read_text(encoding="utf-8"), "original user rules")

    def test_failed_replace_preserves_rules_and_backup(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            rules = root / "Classification_Rules.md"
            rules.write_text("original user rules", encoding="utf-8")
            with patch("atomic_io.os.replace", side_effect=OSError("simulated full disk")):
                with self.assertRaises(OSError):
                    workspace.ensure_workspace_initialized(root, "simple")
            self.assertEqual(rules.read_text(encoding="utf-8"), "original user rules")
            backups = list((root / "scripts/source_id_backups/rule_templates").glob("*/*.md"))
            self.assertEqual(len(backups), 1)
            self.assertEqual(backups[0].read_text(encoding="utf-8"), "original user rules")
            self.assertEqual(list(root.glob("*.tmp")), [])


class PythonSettingsInitializationTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.scripts = self.root / "scripts"
        self.scripts.mkdir()
        for name in ("run_local.sh", "run_notion_sync.sh", "run_notion_daily_sync.sh"):
            (self.scripts / name).touch()
        self.config = self.scripts / ".runtime/tray_settings.json"
        self.config.parent.mkdir()
        self.external = self.root / "external"
        self.external.mkdir()
        (self.external / "Classification_Rules.md").write_text("original external rules", encoding="utf-8")
        self.config.write_text(json.dumps({"workspace_path": str(self.external)}), encoding="utf-8")
        for patcher in (
            patch.object(automation, "SCRIPT_DIR", str(self.scripts)),
            patch.object(automation, "VAULT_ROOT", str(self.root)),
            patch.dict(os.environ, {"LOG2TOPIC_WORKSPACE": ""}),
        ):
            patcher.start()
            self.addCleanup(patcher.stop)

    def run_settings(self, *args):
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            return automation.main(["--mode", "Off", "--config-path", str(self.config), *args])

    def test_failed_initialization_preserves_settings_and_skips_scheduling(self):
        original = self.config.read_bytes()
        with patch.object(automation.os, "name", "posix"), \
                patch.object(automation, "apply_linux_schedule") as schedule, \
                patch.object(automation, "apply_linux_autostart") as startup, \
                patch.object(automation, "ensure_workspace_initialized", side_effect=OSError("read-only vault")):
            self.assertEqual(self.run_settings("--workspace-path", str(self.external), "--rule-template", "simple"), 1)
            schedule.assert_not_called()
            startup.assert_not_called()
        self.assertEqual(self.config.read_bytes(), original)

    def test_reset_to_bundled_template_does_not_touch_previous_external_vault(self):
        with patch.object(automation, "apply_linux_schedule"), patch.object(automation, "apply_linux_autostart"):
            self.assertEqual(self.run_settings("--workspace-path", "", "--rule-template", "simple"), 0)
        self.assertEqual((self.external / "Classification_Rules.md").read_text(encoding="utf-8"), "original external rules")
        self.assertEqual((self.root / "Workspace/Classification_Rules.md").read_text(encoding="utf-8"), workspace.render_rule_template("simple"))
        self.assertEqual(json.loads(self.config.read_text(encoding="utf-8"))["workspace_path"], "")

    def test_environment_override_is_used_when_resetting_saved_selection(self):
        selected = self.root / "environment-vault"
        with patch.dict(os.environ, {"LOG2TOPIC_WORKSPACE": str(selected)}), \
                patch.object(automation, "apply_linux_schedule"), patch.object(automation, "apply_linux_autostart"):
            self.assertEqual(self.run_settings("--workspace-path", "", "--rule-template", "simple"), 0)
        self.assertTrue((selected / "Classification_Rules.md").is_file())
        self.assertFalse((self.root / "Workspace").exists())

    def test_unchanged_legacy_selection_still_initializes_legacy_root(self):
        self.config.write_text('{"workspace_path": ""}', encoding="utf-8")
        with patch.object(automation, "apply_linux_schedule"), patch.object(automation, "apply_linux_autostart"):
            self.assertEqual(self.run_settings("--rule-template", "simple"), 0)
        self.assertEqual((self.root / "Classification_Rules.md").read_text(encoding="utf-8"), workspace.render_rule_template("simple"))
        self.assertFalse((self.root / "Workspace").exists())


@unittest.skipUnless(os.name == "nt", "Windows PowerShell integration")
class WindowsWorkspaceInitializationTests(unittest.TestCase):
    @unittest.skipUnless((ROOT / "runtime/python/python.exe").is_file(), "Bundled runtime not installed")
    def test_initializer_with_embedded_python_runtime(self):
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory) / "User's vault! & 기록"
            result = subprocess.run(
                [str(ROOT / "runtime/python/python.exe"), "-B", str(ROOT / "scripts/initialize_workspace.py"),
                 "--workspace-path", str(target), "--rule-template", "simple"],
                capture_output=True, text=True, errors="replace", timeout=30,
                creationflags=subprocess.CREATE_NO_WINDOW)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertEqual((target / "Classification_Rules.md").read_text(encoding="utf-8"),
                             workspace.render_rule_template("simple"))

    def run_initializer(self, root, target, failing=False):
        scripts = root / "scripts"
        scripts.mkdir(parents=True)
        for name in ("initialize_workspace.py", "workspace_paths.py", "atomic_io.py"):
            shutil.copy2(ROOT / "scripts" / name, scripts / name)
        if failing:
            (scripts / "initialize_workspace.py").write_text("raise SystemExit(7)\n")
        harness = scripts / "harness.ps1"
        # Load only the production initialization function: no scheduler/startup side effects.
        harness.write_text('''param([string]$Source, [string]$Target)
$ErrorActionPreference = "Stop"
$vaultRoot = Split-Path -Parent $PSScriptRoot
$tokens = $null; $errors = $null
$ast = [System.Management.Automation.Language.Parser]::ParseFile($Source, [ref]$tokens, [ref]$errors)
$fn = $ast.Find({ param($node) $node -is [System.Management.Automation.Language.FunctionDefinitionAst] -and $node.Name -eq "Initialize-SelectedWorkspace" }, $true)
$functionPath = Join-Path $PSScriptRoot 'initialize-function.ps1'
[IO.File]::WriteAllText($functionPath, $fn.Extent.Text)
. $functionPath
Initialize-SelectedWorkspace -Path $Target -Template simple
Write-Output "INITIALIZED"
''', encoding="utf-8")
        env = dict(os.environ)
        env.pop("PYTHON_CMD", None)
        env["PATH"] = os.path.dirname(sys.executable) + os.pathsep + env.get("PATH", "")
        powershell = str(Path(os.environ["WINDIR"]) / "System32/WindowsPowerShell/v1.0/powershell.exe")
        return subprocess.run(
            [powershell, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(harness),
             "-Source", str(ROOT / "scripts/configure_automation.ps1"), "-Target", str(target)],
            env=env, capture_output=True, text=True, errors="replace", timeout=30,
            creationflags=subprocess.CREATE_NO_WINDOW,
        )

    def test_paths_with_spaces_apostrophes_exclamation_and_unicode(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / "App's files!"
            target = Path(directory) / "User's vault! & 기록"
            result = self.run_initializer(root, target)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertIn("INITIALIZED", result.stdout)
            self.assertEqual((target / "Classification_Rules.md").read_text(encoding="utf-8"),
                             workspace.render_rule_template("simple"))
            self.assertTrue((target / "Daily_Logs").is_dir())

    def test_initializer_nonzero_exit_is_propagated(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            result = self.run_initializer(root, root / "vault", failing=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertNotIn("INITIALIZED", result.stdout)
            self.assertIn("exit 7", result.stderr)


if __name__ == "__main__":
    unittest.main()
