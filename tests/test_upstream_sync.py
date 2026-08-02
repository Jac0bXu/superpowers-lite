from __future__ import annotations

import json
import os
import stat
import subprocess
import tempfile
import unittest
from pathlib import Path

from scripts import upstream_sync


class DetectionTests(unittest.TestCase):
    def test_unchanged_upstream_detection(self):
        lock = upstream_sync.LockInfo(
            repository="https://github.com/obra/superpowers.git",
            channel="stable",
            release_tag="v6.2.0",
            commit_sha="abc123",
        )
        release = upstream_sync.ReleaseInfo(
            channel="stable",
            tag="v6.2.0",
            sha="abc123",
            notes="",
        )

        result = upstream_sync.detect_update(lock, release, existing_pr=None)

        self.assertFalse(result.changed)
        self.assertFalse(result.duplicate)
        self.assertEqual(result.reason, "unchanged")

    def test_new_release_detection_outputs_old_and_new_versions(self):
        lock = upstream_sync.LockInfo(
            repository="https://github.com/obra/superpowers.git",
            channel="stable",
            release_tag="v6.2.0",
            commit_sha="oldsha",
        )
        release = upstream_sync.ReleaseInfo(
            channel="stable",
            tag="v6.3.0",
            sha="newsha",
            notes="Fixes",
        )

        result = upstream_sync.detect_update(lock, release, existing_pr=None)

        self.assertTrue(result.changed)
        self.assertFalse(result.duplicate)
        self.assertEqual(result.old_tag, "v6.2.0")
        self.assertEqual(result.old_sha, "oldsha")
        self.assertEqual(result.new_tag, "v6.3.0")
        self.assertEqual(result.new_sha, "newsha")

    def test_existing_pr_deduplicates_update(self):
        lock = upstream_sync.LockInfo(
            repository="https://github.com/obra/superpowers.git",
            channel="stable",
            release_tag="v6.2.0",
            commit_sha="oldsha",
        )
        release = upstream_sync.ReleaseInfo(
            channel="stable",
            tag="v6.3.0",
            sha="newsha",
            notes="Fixes",
        )

        result = upstream_sync.detect_update(
            lock,
            release,
            existing_pr="https://github.com/Jac0bXu/superpowers-lite/pull/1",
        )

        self.assertTrue(result.changed)
        self.assertTrue(result.duplicate)
        self.assertEqual(result.pr_url, "https://github.com/Jac0bXu/superpowers-lite/pull/1")

    def test_stable_release_and_main_channel_selection_are_distinct(self):
        api = upstream_sync.FakeGitHubApi(
            latest_release={
                "tag_name": "v6.2.0",
                "body": "Stable notes",
            },
            tag_sha="stable-sha",
            main_sha="main-sha",
        )

        stable = upstream_sync.resolve_channel(api, "stable")
        main = upstream_sync.resolve_channel(api, "main")

        self.assertEqual((stable.tag, stable.sha), ("v6.2.0", "stable-sha"))
        self.assertEqual((main.tag, main.sha), ("main", "main-sha"))
        self.assertEqual(stable.notes, "Stable notes")

    def test_write_lock_uses_resolved_release_channel(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "upstream.lock.json"
            previous = upstream_sync.LockInfo(
                repository="https://github.com/obra/superpowers.git",
                channel="stable",
                release_tag="v6.2.0",
                commit_sha="oldsha",
            )

            upstream_sync.write_lock(
                path,
                previous=previous,
                release=upstream_sync.ReleaseInfo(
                    channel="main",
                    tag="main",
                    sha="a" * 40,
                    notes="",
                ),
                lite_version="0.1.0+codex.test",
            )

            data = json.loads(path.read_text(encoding="utf-8"))
            self.assertEqual(data["tracked_channel"], "main")


class CodexArgumentTests(unittest.TestCase):
    def test_validates_safe_model_and_effort_arguments(self):
        with self.assertRaisesRegex(ValueError, "invalid model"):
            upstream_sync.validate_model_effort("gpt 5", "high")
        with self.assertRaisesRegex(ValueError, "invalid effort"):
            upstream_sync.validate_model_effort("gpt-5.6-sol", "extreme")

    def test_codex_args_pass_model_and_effort_separately(self):
        args = upstream_sync.codex_exec_args(
            codex_bin="codex",
            model="gpt-5.6-sol",
            effort="xhigh",
            worktree=Path("/tmp/worktree"),
        )

        self.assertEqual(args[0:4], ["codex", "exec", "--model", "gpt-5.6-sol"])
        self.assertIn("-c", args)
        self.assertIn('model_reasoning_effort="xhigh"', args)
        self.assertIn("--cd", args)
        self.assertIn("-", args)


class OrchestrationTests(unittest.TestCase):
    def test_dry_run_orchestration_invokes_fake_dradar_and_codex_without_commit_push_or_pr(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            worktree = root / "worktree"
            worktree.mkdir()
            (worktree / "docs").mkdir()
            (worktree / "docs" / "LITE_RATIONALE.md").write_text("Lite rationale\n", encoding="utf-8")
            (worktree / "docs" / "LITE_DELTA.md").write_text("Lite delta\n", encoding="utf-8")

            selector_log = root / "selector.log"
            selector = root / "fake-selector"
            selector.write_text(
                "#!/usr/bin/env python3\n"
                "import json, pathlib\n"
                f"pathlib.Path({str(selector_log)!r}).write_text('selector\\n')\n"
                "print(json.dumps({'mode':'dradar','model':'gpt-5.6-sol','effort':'xhigh','iq':150.0,'valid_tasks':9,'source_timestamp':'2026-08-01T17:30:00+00:00'}))\n",
                encoding="utf-8",
            )
            selector.chmod(selector.stat().st_mode | stat.S_IXUSR)

            codex_log = root / "codex-args.json"
            codex = root / "fake-codex"
            codex.write_text(
                "#!/usr/bin/env python3\n"
                "import json, pathlib, sys\n"
                f"pathlib.Path({str(codex_log)!r}).write_text(json.dumps(sys.argv))\n"
                "sys.stdin.read()\n",
                encoding="utf-8",
            )
            codex.chmod(codex.stat().st_mode | stat.S_IXUSR)

            recorder = upstream_sync.CommandRecorder()
            result = upstream_sync.run_update_orchestration(
                worktree=worktree,
                old_tag="v6.2.0",
                old_sha="oldsha",
                new_tag="v6.3.0",
                new_sha="newsha",
                release_notes="notes",
                selector_bin=selector,
                codex_bin=codex,
                dry_run=True,
                command_runner=recorder,
                changed_files=["skills/brainstorming/SKILL.md"],
                changed_diff="diff --git a/skills/brainstorming/SKILL.md b/skills/brainstorming/SKILL.md\n",
            )

            self.assertEqual(result["model"], "gpt-5.6-sol")
            self.assertTrue(selector_log.exists())
            self.assertTrue(codex_log.exists())
            commands = [" ".join(command) for command in recorder.commands]
            self.assertFalse(any("git commit" in command for command in commands))
            self.assertFalse(any("git push" in command for command in commands))
            self.assertFalse(any("gh pr create" in command for command in commands))

    def test_mechanical_updates_preserve_executable_mode(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            subprocess.run(["git", "init"], cwd=root, check=True, capture_output=True)
            subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=root, check=True)
            subprocess.run(["git", "config", "user.name", "Test"], cwd=root, check=True)
            script = root / "skills" / "demo" / "run.sh"
            script.parent.mkdir(parents=True)
            script.write_text("#!/usr/bin/env bash\necho old\n", encoding="utf-8")
            subprocess.run(["git", "add", "skills/demo/run.sh"], cwd=root, check=True)
            subprocess.run(["git", "commit", "-m", "old"], cwd=root, check=True, capture_output=True)
            old_sha = subprocess.run(["git", "rev-parse", "HEAD"], cwd=root, check=True, text=True, capture_output=True).stdout.strip()
            script.write_text("#!/usr/bin/env bash\necho new\n", encoding="utf-8")
            script.chmod(script.stat().st_mode | stat.S_IXUSR)
            subprocess.run(["git", "add", "skills/demo/run.sh"], cwd=root, check=True)
            subprocess.run(["git", "commit", "-m", "new"], cwd=root, check=True, capture_output=True)
            new_sha = subprocess.run(["git", "rev-parse", "HEAD"], cwd=root, check=True, text=True, capture_output=True).stdout.strip()
            subprocess.run(["git", "checkout", old_sha], cwd=root, check=True, capture_output=True)

            plan = upstream_sync.apply_mechanical_updates(
                worktree=root,
                old_sha=old_sha,
                new_sha=new_sha,
                changed_files=["skills/demo/run.sh"],
            )

            self.assertEqual(plan.mechanical, ["skills/demo/run.sh"])
            self.assertTrue(os.access(script, os.X_OK))

    def test_ref_sha_verification_rejects_mismatch(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            subprocess.run(["git", "init"], cwd=root, check=True, capture_output=True)
            subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=root, check=True)
            subprocess.run(["git", "config", "user.name", "Test"], cwd=root, check=True)
            (root / "file.txt").write_text("one\n", encoding="utf-8")
            subprocess.run(["git", "add", "file.txt"], cwd=root, check=True)
            subprocess.run(["git", "commit", "-m", "one"], cwd=root, check=True, capture_output=True)
            sha = subprocess.run(["git", "rev-parse", "HEAD"], cwd=root, check=True, text=True, capture_output=True).stdout.strip()
            subprocess.run(["git", "tag", "-a", "v1.0.0", "-m", "v1.0.0"], cwd=root, check=True)

            upstream_sync.verify_ref_sha(root, "v1.0.0", sha)
            with self.assertRaisesRegex(RuntimeError, "expected"):
                upstream_sync.verify_ref_sha(root, "v1.0.0", "b" * 40)


class WorkflowSafetyTests(unittest.TestCase):
    def test_update_job_is_canonical_repo_and_default_branch_only(self):
        workflow = (Path(__file__).resolve().parents[1] / ".github" / "workflows" / "sync-upstream.yml").read_text(encoding="utf-8")

        self.assertIn("github.repository == 'Jac0bXu/superpowers-lite'", workflow)
        self.assertIn("github.ref == 'refs/heads/main'", workflow)

    def test_override_inputs_are_passed_through_environment_variables(self):
        workflow = (Path(__file__).resolve().parents[1] / ".github" / "workflows" / "sync-upstream.yml").read_text(encoding="utf-8")
        run_block = workflow.split("run: |\n          args=()", 1)[1]

        self.assertIn("UPDATE_OVERRIDE_MODEL:", workflow)
        self.assertIn("UPDATE_OVERRIDE_EFFORT:", workflow)
        self.assertIn('args+=(--override-model "$UPDATE_OVERRIDE_MODEL")', run_block)
        self.assertNotIn("inputs.override_model", run_block)

    def test_deploy_uses_committed_archive_not_working_tree_rsync(self):
        deploy = (Path(__file__).resolve().parents[1] / "scripts" / "deploy_plugin.sh").read_text(encoding="utf-8")

        self.assertIn("git archive HEAD", deploy)
        self.assertNotIn('"$repo_path/" "$stage_dir/superpowers-lite/"', deploy)


if __name__ == "__main__":
    unittest.main()
