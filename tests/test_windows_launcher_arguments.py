"""Run launchers against inert Python fixtures; never contact external services."""

import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


@unittest.skipUnless(os.name == "nt", "Windows batch integration")
class WindowsLauncherArgumentTests(unittest.TestCase):
    def test_exclamation_paths_and_arguments_survive_all_launchers(self):
        cases = (
            ("run_local.bat", "hierarchical_classifier.py", []),
            ("run_notion_sync.bat", "sync_to_notion.py", ["--no-persist-source-ids"]),
            ("run_notion_daily_sync.bat", "sync_to_notion.py", ["--all-daily"]),
            ("run_cloudinary_cleanup.bat", "cloudinary_cleanup.py", []),
        )
        for launcher, target_script, extra in cases:
            with self.subTest(launcher=launcher), tempfile.TemporaryDirectory() as directory:
                root = Path(directory) / "Log2Topic! App"
                scripts = root / "scripts"
                scripts.mkdir(parents=True)
                shutil.copy2(ROOT / "scripts" / launcher, scripts / launcher)
                (scripts / "resolve_python.bat").write_text(
                    '@echo off\nset PYTHON_CMD="' + sys.executable + '"\nexit /b 0\n', encoding="ascii")
                for name in ("hierarchical_classifier.py", "sync_to_notion.py", "cloudinary_cleanup.py"):
                    (scripts / name).write_text(
                        "import json,sys\nfrom pathlib import Path\n"
                        "Path(__file__).with_suffix('.args.json').write_text(json.dumps(sys.argv[1:]))\n",
                        encoding="utf-8")
                value = str(root / "Daily! Notes" / "test! entry.md")
                result = subprocess.run(
                    ["cmd.exe", "/d", "/v:off", "/c", "call", str(scripts / launcher), "--nopause", *extra, "--file", value],
                    cwd=root, capture_output=True, timeout=30, creationflags=subprocess.CREATE_NO_WINDOW)
                self.assertEqual(result.returncode, 0, (result.stdout + result.stderr).decode(errors="replace"))
                args = json.loads((scripts / target_script).with_suffix(".args.json").read_text())
                self.assertEqual(args[-2:], ["--file", value])
                self.assertNotIn("--nopause", args)
                if launcher == "run_notion_sync.bat":
                    self.assertNotIn("--no-persist-source-ids", args)
                    classify_args = json.loads((scripts / "hierarchical_classifier.args.json").read_text())
                    self.assertIn("--no-persist-source-ids", classify_args)


if __name__ == "__main__":
    unittest.main()
