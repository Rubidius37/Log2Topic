"""Settings and tray consumers use the selected vault's state directory."""

import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import configure_automation


class WorkspaceStateConsumerTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix="state-consumers-")
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.app = self.root / "Application"
        self.scripts = self.app / "scripts"
        self.scripts.mkdir(parents=True)
        self.external = self.root / "External Vault"
        self.external.mkdir()
        self.original = "Original fictional classification rules.\n"
        (self.external / "Classification_Rules.md").write_text(self.original, encoding="utf-8")

    def test_python_settings_back_up_template_in_external_workspace(self):
        for filename in ("run_local.sh", "run_notion_sync.sh", "run_notion_daily_sync.sh"):
            (self.scripts / filename).touch()
        config = self.scripts / ".runtime" / "tray_settings.json"
        with patch.object(configure_automation, "SCRIPT_DIR", str(self.scripts)), \
                patch.object(configure_automation, "VAULT_ROOT", str(self.app)), \
                patch.object(configure_automation, "apply_linux_schedule"), \
                patch.object(configure_automation, "apply_linux_autostart"):
            result = configure_automation.main([
                "--mode", "Off", "--workspace-path", str(self.external),
                "--rule-template", "simple", "--config-path", str(config),
            ])
        self.assertEqual(result, 0)
        self.assertEqual(json.loads(config.read_text(encoding="utf-8"))["workspace_path"], str(self.external))
        backups = list((self.external / "scripts" / "source_id_backups").rglob("Classification_Rules.md"))
        self.assertEqual(len(backups), 1)
        self.assertEqual(backups[0].read_text(encoding="utf-8"), self.original)
        self.assertFalse((self.scripts / "source_id_backups").exists())

    def check_dashboard_launcher(self, extension):
        launcher = self.scripts / ("run_classification_review_dashboard." + extension)
        shutil.copy2(ROOT / "scripts" / launcher.name, launcher)
        shutil.copy2(ROOT / "scripts" / "workspace_paths.py", self.scripts)
        (self.scripts / "classification_review_dashboard.py").write_text(
            "import sys\nprint('stub stdout')\nprint('stub stderr', file=sys.stderr)\n"
            "print('|'.join(sys.argv[1:]))\nsys.exit(7 if '--fail' in sys.argv else 0)\n",
            encoding="utf-8")
        if extension == "bat":
            (self.scripts / "resolve_python.bat").write_text(
                f'@echo off\nset "PYTHON_CMD="{sys.executable}""\nexit /b 0\n', encoding="utf-8")
            command = [os.environ.get("COMSPEC", "cmd.exe"), "/d", "/c", str(launcher)]
        else:
            import shlex
            (self.scripts / "resolve_python.sh").write_text(
                f"PYTHON_CMD={shlex.quote(sys.executable)}\n", encoding="utf-8", newline="\n")
            command = ["sh", str(launcher)]
        config = self.scripts / ".runtime" / "tray_settings.json"
        config.parent.mkdir()
        env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1", PYTHONUTF8="1")
        for mode in ("environment", "settings"):
            with self.subTest(mode=mode):
                workspace = self.root / (mode + " workspace & selected!")
                workspace.mkdir()
                env.pop("LOG2TOPIC_WORKSPACE", None)
                if mode == "environment":
                    env["LOG2TOPIC_WORKSPACE"] = str(workspace)
                else:
                    config.write_text(json.dumps({"workspace_path": str(workspace)}), encoding="utf-8")
                result = subprocess.run(command + ["--nopause"], env=env,
                                        capture_output=True, text=True, encoding="utf-8", timeout=20)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                result = subprocess.run(command + ["--nopause", "--fail"], env=env,
                                        capture_output=True, text=True, encoding="utf-8", timeout=20)
                self.assertNotEqual(result.returncode, 0)
                log = workspace / "scripts" / "reports" / "classification_review_dashboard.log"
                text = log.read_text(encoding="utf-8")
                self.assertIn("stub stdout", text)
                self.assertIn("stub stderr", text)
                self.assertIn("--nopause|--fail", text)
                self.assertEqual(text.count("stub stdout"), 2)
                self.assertFalse((self.scripts / "reports").exists())
        (self.scripts / "workspace_paths.py").write_text("raise RuntimeError('resolver failed')\n", encoding="utf-8")
        result = subprocess.run(command + ["--nopause"], env=env, capture_output=True,
                                text=True, encoding="utf-8", timeout=20)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("resolver failed", result.stderr)
        self.assertIn("Could not resolve the workspace log directory", result.stdout + result.stderr)

    @unittest.skipUnless(os.name == "nt", "Windows dashboard launcher")
    def test_dashboard_batch_logs_follow_selected_workspace(self):
        self.check_dashboard_launcher("bat")

    @unittest.skipUnless(os.name == "posix", "POSIX dashboard launcher")
    def test_dashboard_shell_logs_follow_selected_workspace(self):
        self.check_dashboard_launcher("sh")

    def test_initializer_cli_uses_workspace_backup_directory(self):
        executed = subprocess.run([sys.executable, "-B", str(ROOT / "scripts/initialize_workspace.py"),
                                   "--workspace-path", str(self.external), "--rule-template", "simple"],
                                  capture_output=True, text=True, encoding="utf-8", timeout=20)
        self.assertEqual(executed.returncode, 0, executed.stdout + executed.stderr)
        backups = list((self.external / "scripts" / "source_id_backups").rglob("Classification_Rules.md"))
        self.assertEqual(len(backups), 1)
        self.assertEqual(backups[0].read_text(encoding="utf-8"), self.original)

    @staticmethod
    def ps_quote(value):
        return "'" + str(value).replace("'", "''") + "'"

    def run_powershell(self, code):
        import base64
        powershell = Path(os.environ["SystemRoot"]) / "System32/WindowsPowerShell/v1.0/powershell.exe"
        env = dict(os.environ)
        env["PSModulePath"] = str(powershell.parent / "Modules")
        return subprocess.run(
            [str(powershell), "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-EncodedCommand",
             base64.b64encode(code.encode("utf-16-le")).decode("ascii")],
            capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=20,
            creationflags=subprocess.CREATE_NO_WINDOW, env=env,
        )

    @unittest.skipUnless(os.name == "nt", "Windows PowerShell consumers")
    def test_powershell_tray_checks_the_current_dashboard_exit(self):
        source = (ROOT / "scripts" / "log2topic_tray.ps1").read_text(encoding="utf-8-sig")
        functions = [re.search(r"(?ms)^function " + name + r" \{.*?^\}", source).group()
                     for name in ("Get-UiText", "Start-InternalBatch", "Update-ClassificationJobs")]
        launcher = self.scripts / "run_classification_review_dashboard.bat"
        launcher.write_text('@echo off\n>"%TEMP%Log2Topic-%LOG2TOPIC_TRAY_REQUEST%.txt" '
                            'echo Classification_Rules.md line 8 - test\nexit /b 1\n', encoding="ascii")
        probe = self.scripts / "tray-alert-probe.ps1"
        probe.write_text("\n".join([
            "$ErrorActionPreference = 'Stop'",
            "Set-StrictMode -Version Latest",
            f"$vaultRoot = {self.ps_quote(self.app)}",
            f"$env:TMP = $env:TEMP = {self.ps_quote(self.root)}",
            "$script:useKoreanUi = $false",
            "$script:classificationJobs = New-Object Collections.ArrayList",
            "$script:classificationTimer = New-Object Diagnostics.Stopwatch",
            "function Show-Notification { param($Title, $Message, $Icon) Write-Output $Message }",
            *functions,
            'Start-InternalBatch -Filename "run_classification_review_dashboard.bat" -Arguments "--nopause" -Hidden',
            "if (-not $script:classificationJobs[0].Process.WaitForExit(10000)) { throw 'Timeout' }",
            "Update-ClassificationJobs",
            "if ($script:classificationJobs.Count -or $script:classificationTimer.IsRunning) { throw 'Not stopped' }",
        ]), encoding="utf-8-sig")
        result = self.run_powershell("& " + self.ps_quote(probe))
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(result.stdout.strip(), "Classification_Rules.md line 8 - test")
        self.assertFalse(list(self.root.glob("Log2Topic-*.txt")))

    @unittest.skipUnless(os.name == "nt", "Windows PowerShell consumers")
    def test_powershell_tray_resolves_current_workspace_each_time(self):
        source = (ROOT / "scripts" / "log2topic_tray.ps1").read_text(encoding="utf-8-sig")
        functions = []
        for name in ("Get-DefaultSettings", "Get-TraySettings", "Get-WorkspaceRoot", "Get-WorkspaceStateDirectory"):
            functions.append(re.search(r"(?ms)^function " + name + r" \{.*?^\}", source).group())
        bundled = self.app / "Workspace"
        bundled.mkdir()
        rules = bundled / "Classification_Rules.md"
        rules.touch()
        config = self.scripts / "tray_settings.json"
        config.write_text(json.dumps({"workspace_path": str(self.external)}, ensure_ascii=False), encoding="utf-8")
        code = "\n".join([
            "$ErrorActionPreference = 'Stop'",
            f"$PSScriptRoot = {self.ps_quote(self.scripts)}",
            f"$vaultRoot = {self.ps_quote(self.app)}",
            f"$configPath = {self.ps_quote(config)}",
            *functions,
            "$results = @()",
            "$env:LOG2TOPIC_WORKSPACE = ''",
            "$results += (Get-WorkspaceStateDirectory)",
            f"$env:LOG2TOPIC_WORKSPACE = {self.ps_quote(bundled)}",
            "$results += (Get-WorkspaceStateDirectory)",
            f"$env:LOG2TOPIC_WORKSPACE = {self.ps_quote(self.app)}",
            "$results += (Get-WorkspaceStateDirectory)",
            f"Remove-Item -LiteralPath {self.ps_quote(rules)}",
            "$results += (Get-WorkspaceStateDirectory)",
            "[Console]::OutputEncoding = New-Object Text.UTF8Encoding($false)",
            "ConvertTo-Json -InputObject $results -Compress",
        ])
        probe = self.scripts / "tray-state-probe.ps1"
        probe.write_text(code, encoding="utf-8-sig")
        result = self.run_powershell("& " + self.ps_quote(probe))
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        actual = [os.path.normcase(os.path.normpath(path)) for path in json.loads(result.stdout)]
        expected = [self.external / "scripts", self.scripts, self.scripts / "root-workspace", self.scripts]
        self.assertEqual(actual, [os.path.normcase(str(path)) for path in expected])


if __name__ == "__main__":
    unittest.main()
