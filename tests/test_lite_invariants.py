from __future__ import annotations

import json
import re
import os
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


class LiteInvariantTests(unittest.TestCase):
    def test_using_superpowers_skill_is_omitted(self):
        self.assertFalse((ROOT / "skills" / "using-superpowers").exists())

    def test_plugin_manifest_is_valid_for_lite_namespace(self):
        manifest = json.loads((ROOT / ".codex-plugin" / "plugin.json").read_text(encoding="utf-8"))

        self.assertEqual(manifest["name"], "superpowers-lite")
        self.assertRegex(manifest["version"], r"^0\.1\.0\+codex\.[0-9A-Za-z.-]+$")
        self.assertEqual(manifest["skills"], "./skills/")
        self.assertIn("Superpowers Lite", manifest["interface"]["displayName"])

    def test_lite_delta_accounts_for_every_retained_skill_file(self):
        delta = (ROOT / "docs" / "LITE_DELTA.md").read_text(encoding="utf-8")
        retained = sorted(
            path.relative_to(ROOT).as_posix()
            for path in (ROOT / "skills").glob("**/*")
            if path.is_file()
            and "/agents/" not in path.as_posix()
        )

        missing = [path for path in retained if path not in delta]
        self.assertEqual(missing, [])

    def test_lite_delta_records_omitted_startup_enforcer(self):
        delta = (ROOT / "docs" / "LITE_DELTA.md").read_text(encoding="utf-8")

        self.assertRegex(delta, re.compile(r"skills/using-superpowers.*omitted", re.IGNORECASE | re.DOTALL))

    def test_retained_upstream_helper_scripts_are_executable(self):
        scripts = [
            ROOT / "skills" / "subagent-driven-development" / "scripts" / "task-brief",
            ROOT / "skills" / "subagent-driven-development" / "scripts" / "sdd-workspace",
            ROOT / "skills" / "subagent-driven-development" / "scripts" / "review-package",
            ROOT / "skills" / "brainstorming" / "scripts" / "start-server.sh",
            ROOT / "skills" / "brainstorming" / "scripts" / "stop-server.sh",
        ]

        non_executable = [
            path.relative_to(ROOT).as_posix()
            for path in scripts
            if not os.access(path, os.X_OK)
        ]
        self.assertEqual(non_executable, [])


if __name__ == "__main__":
    unittest.main()
