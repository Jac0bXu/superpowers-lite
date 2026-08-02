#!/usr/bin/env python3
from __future__ import annotations

import argparse
import base64
import json
import os
import re
import subprocess
import sys
import tempfile
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable, Sequence
from urllib.error import HTTPError
from urllib.parse import quote
from urllib.request import Request, urlopen


UPSTREAM_REPOSITORY = "https://github.com/obra/superpowers.git"
UPSTREAM_API_REPO = "obra/superpowers"
TARGET_API_REPO = "Jac0bXu/superpowers-lite"
VALID_CHANNELS = {"stable", "main"}
SAFE_MODEL = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")
VALID_EFFORTS = {"low", "medium", "high", "xhigh", "max", "ultra"}
OMITTED_SKILL_PREFIXES = ("skills/using-superpowers",)


@dataclass(frozen=True)
class LockInfo:
    repository: str
    channel: str
    release_tag: str
    commit_sha: str


@dataclass(frozen=True)
class ReleaseInfo:
    channel: str
    tag: str
    sha: str
    notes: str


@dataclass(frozen=True)
class DetectionResult:
    changed: bool
    duplicate: bool
    reason: str
    old_tag: str
    old_sha: str
    new_tag: str
    new_sha: str
    branch: str
    pr_url: str | None = None
    release_notes_b64: str = ""


class CommandRecorder:
    def __init__(self) -> None:
        self.commands: list[list[str]] = []

    def run(self, command: Sequence[str], cwd: Path | None = None) -> subprocess.CompletedProcess[str]:
        self.commands.append([str(part) for part in command])
        return subprocess.CompletedProcess(command, 0, "", "")


class SubprocessRunner:
    def run(self, command: Sequence[str], cwd: Path | None = None) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [str(part) for part in command],
            cwd=cwd,
            check=True,
            text=True,
            capture_output=True,
        )


class GitHubApi:
    def __init__(
        self,
        *,
        upstream_repo: str = UPSTREAM_API_REPO,
        target_repo: str = TARGET_API_REPO,
        token: str | None = None,
    ) -> None:
        self.upstream_repo = upstream_repo
        self.target_repo = target_repo
        self.token = token

    def _json(self, path: str) -> Any:
        headers = {
            "Accept": "application/vnd.github+json",
            "User-Agent": "superpowers-lite-updater/1",
            "X-GitHub-Api-Version": "2022-11-28",
        }
        if self.token:
            headers["Authorization"] = f"Bearer {self.token}"
        request = Request(f"https://api.github.com{path}", headers=headers)
        with urlopen(request, timeout=15) as response:
            return json.load(response)

    def latest_release(self) -> dict[str, Any]:
        data = self._json(f"/repos/{self.upstream_repo}/releases/latest")
        if data.get("draft") or data.get("prerelease"):
            raise RuntimeError("latest release is not stable")
        return data

    def tag_commit_sha(self, tag: str) -> str:
        ref = self._json(f"/repos/{self.upstream_repo}/git/ref/tags/{quote(tag, safe='')}")
        obj = ref.get("object") if isinstance(ref, dict) else None
        if not isinstance(obj, dict) or not isinstance(obj.get("sha"), str):
            raise RuntimeError(f"unable to resolve tag {tag}")
        if obj.get("type") == "commit":
            return obj["sha"]
        if obj.get("type") == "tag":
            tag_obj = self._json(f"/repos/{self.upstream_repo}/git/tags/{obj['sha']}")
            target = tag_obj.get("object") if isinstance(tag_obj, dict) else None
            if isinstance(target, dict) and target.get("type") == "commit" and isinstance(target.get("sha"), str):
                return target["sha"]
        raise RuntimeError(f"tag {tag} does not resolve to a commit")

    def main_commit_sha(self) -> str:
        branch = self._json(f"/repos/{self.upstream_repo}/branches/main")
        commit = branch.get("commit") if isinstance(branch, dict) else None
        sha = commit.get("sha") if isinstance(commit, dict) else None
        if not isinstance(sha, str):
            raise RuntimeError("unable to resolve upstream main")
        return sha

    def existing_update_pr(self, branch: str) -> str | None:
        owner = self.target_repo.split("/", 1)[0]
        head = quote(f"{owner}:{branch}", safe="")
        pulls = self._json(f"/repos/{self.target_repo}/pulls?state=open&head={head}")
        if isinstance(pulls, list) and pulls:
            url = pulls[0].get("html_url")
            return url if isinstance(url, str) else "open-pr"
        return None

    def existing_update_branch(self, branch: str) -> str | None:
        try:
            self._json(f"/repos/{self.target_repo}/git/ref/heads/{quote(branch, safe='')}")
        except HTTPError as exc:
            if exc.code == 404:
                return None
            raise
        return f"https://github.com/{self.target_repo}/tree/{branch}"


class FakeGitHubApi:
    def __init__(self, *, latest_release: dict[str, Any], tag_sha: str, main_sha: str) -> None:
        self._latest_release = latest_release
        self._tag_sha = tag_sha
        self._main_sha = main_sha

    def latest_release(self) -> dict[str, Any]:
        return self._latest_release

    def tag_commit_sha(self, tag: str) -> str:
        return self._tag_sha

    def main_commit_sha(self) -> str:
        return self._main_sha


def load_lock(path: Path) -> LockInfo:
    data = json.loads(path.read_text(encoding="utf-8"))
    return LockInfo(
        repository=str(data["upstream_repository"]),
        channel=str(data["tracked_channel"]),
        release_tag=str(data["release_tag"]),
        commit_sha=str(data["commit_sha"]),
    )


def write_lock(path: Path, *, previous: LockInfo, release: ReleaseInfo, lite_version: str) -> None:
    data = {
        "upstream_repository": previous.repository,
        "tracked_channel": release.channel,
        "release_tag": release.tag,
        "commit_sha": release.sha,
        "updated_at": datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z"),
        "lite_version": lite_version,
        "codex_cachebuster": lite_version.split("+", 1)[1] if "+" in lite_version else "",
    }
    path.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def resolve_channel(api: GitHubApi | FakeGitHubApi, channel: str) -> ReleaseInfo:
    if channel not in VALID_CHANNELS:
        raise ValueError(f"unsupported channel: {channel}")
    if channel == "main":
        sha = api.main_commit_sha()
        return ReleaseInfo(channel="main", tag="main", sha=sha, notes="Manual main-channel sync.")
    release = api.latest_release()
    tag = release.get("tag_name")
    if not isinstance(tag, str) or not tag:
        raise RuntimeError("latest release has no tag_name")
    return ReleaseInfo(
        channel="stable",
        tag=tag,
        sha=api.tag_commit_sha(tag),
        notes=str(release.get("body") or ""),
    )


def update_branch_for_tag(tag: str) -> str:
    safe = re.sub(r"[^A-Za-z0-9._-]+", "-", tag).strip("-")
    if not safe:
        raise ValueError("tag cannot form an update branch")
    return f"automation/sync-superpowers-{safe}"


def _git_bytes(args: Sequence[str], cwd: Path) -> bytes:
    completed = subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True)
    return completed.stdout


def _git_exists(args: Sequence[str], cwd: Path) -> bool:
    completed = subprocess.run(["git", *args], cwd=cwd, text=True, capture_output=True)
    return completed.returncode == 0


def _path_from_ref(cwd: Path, ref: str, path: str) -> bytes | None:
    completed = subprocess.run(
        ["git", "show", f"{ref}:{path}"],
        cwd=cwd,
        capture_output=True,
    )
    if completed.returncode != 0:
        return None
    return completed.stdout


def _mode_from_ref(cwd: Path, ref: str, path: str) -> str | None:
    completed = subprocess.run(
        ["git", "ls-tree", ref, "--", path],
        cwd=cwd,
        text=True,
        capture_output=True,
        check=True,
    )
    if not completed.stdout.strip():
        return None
    return completed.stdout.split(maxsplit=1)[0]


def _apply_mode(destination: Path, mode: str | None) -> None:
    if mode == "100755":
        destination.chmod(destination.stat().st_mode | 0o111)
    elif mode == "100644":
        destination.chmod(destination.stat().st_mode & ~0o111)


def verify_ref_sha(worktree: Path, ref: str, expected_sha: str) -> None:
    if not re.fullmatch(r"[0-9a-f]{40}", expected_sha):
        raise ValueError("expected SHA must be a full 40-character hex commit")
    git_ref = "upstream/main" if ref == "main" else f"{ref}^{{commit}}"
    completed = subprocess.run(
        ["git", "rev-parse", git_ref],
        cwd=worktree,
        text=True,
        capture_output=True,
        check=True,
    )
    actual = completed.stdout.strip()
    if actual != expected_sha:
        raise RuntimeError(f"{ref} resolved to {actual}, expected {expected_sha}")


@dataclass(frozen=True)
class MergePlan:
    mechanical: list[str]
    codex: list[str]
    omitted: list[str]


def apply_mechanical_updates(
    *,
    worktree: Path,
    old_sha: str,
    new_sha: str,
    changed_files: list[str],
) -> MergePlan:
    mechanical: list[str] = []
    codex: list[str] = []
    omitted: list[str] = []

    for path in changed_files:
        if path.startswith(OMITTED_SKILL_PREFIXES):
            omitted.append(path)
            continue
        retained_surface = path.startswith("skills/")
        if not retained_surface:
            omitted.append(path)
            continue

        destination = worktree / path
        old_content = _path_from_ref(worktree, old_sha, path)
        new_content = _path_from_ref(worktree, new_sha, path)
        current_content = destination.read_bytes() if destination.exists() else None

        if old_content is None:
            if new_content is None:
                omitted.append(path)
            else:
                destination.parent.mkdir(parents=True, exist_ok=True)
                destination.write_bytes(new_content)
                _apply_mode(destination, _mode_from_ref(worktree, new_sha, path))
                mechanical.append(path)
            continue

        if current_content == old_content:
            if new_content is None:
                destination.unlink()
            else:
                destination.parent.mkdir(parents=True, exist_ok=True)
                destination.write_bytes(new_content)
                _apply_mode(destination, _mode_from_ref(worktree, new_sha, path))
            mechanical.append(path)
        elif new_content != old_content:
            codex.append(path)

    return MergePlan(mechanical=mechanical, codex=codex, omitted=omitted)


def detect_update(lock: LockInfo, release: ReleaseInfo, existing_pr: str | None) -> DetectionResult:
    branch = update_branch_for_tag(release.tag)
    notes = base64.b64encode(release.notes.encode("utf-8")).decode("ascii")
    if lock.commit_sha == release.sha:
        return DetectionResult(
            changed=False,
            duplicate=False,
            reason="unchanged",
            old_tag=lock.release_tag,
            old_sha=lock.commit_sha,
            new_tag=release.tag,
            new_sha=release.sha,
            branch=branch,
            release_notes_b64=notes,
        )
    if existing_pr:
        return DetectionResult(
            changed=True,
            duplicate=True,
            reason="existing-pr",
            old_tag=lock.release_tag,
            old_sha=lock.commit_sha,
            new_tag=release.tag,
            new_sha=release.sha,
            branch=branch,
            pr_url=existing_pr,
            release_notes_b64=notes,
        )
    return DetectionResult(
        changed=True,
        duplicate=False,
        reason="new-release",
        old_tag=lock.release_tag,
        old_sha=lock.commit_sha,
        new_tag=release.tag,
        new_sha=release.sha,
        branch=branch,
        release_notes_b64=notes,
    )


def validate_model_effort(model: str, effort: str) -> None:
    if SAFE_MODEL.fullmatch(model) is None:
        raise ValueError("invalid model")
    if effort not in VALID_EFFORTS:
        raise ValueError("invalid effort")


def codex_exec_args(codex_bin: str | Path, model: str, effort: str, worktree: Path) -> list[str]:
    validate_model_effort(model, effort)
    return [
        str(codex_bin),
        "exec",
        "--model",
        model,
        "-c",
        f'model_reasoning_effort="{effort}"',
        "--sandbox",
        "workspace-write",
        "--ask-for-approval",
        "never",
        "--cd",
        str(worktree),
        "-",
    ]


def build_codex_prompt(
    *,
    worktree: Path,
    old_tag: str,
    old_sha: str,
    new_tag: str,
    new_sha: str,
    release_notes: str,
    changed_files: Iterable[str],
    changed_diff: str,
    verification_commands: Iterable[str],
) -> str:
    rationale = (worktree / "docs" / "LITE_RATIONALE.md").read_text(encoding="utf-8")
    delta = (worktree / "docs" / "LITE_DELTA.md").read_text(encoding="utf-8")
    files = "\n".join(f"- {path}" for path in changed_files)
    commands = "\n".join(f"- `{command}`" for command in verification_commands)
    return f"""You are updating Superpowers Lite from upstream Superpowers.

Old upstream: {old_tag} ({old_sha})
New upstream: {new_tag} ({new_sha})

Upstream release notes:
{release_notes}

Actual changed files:
{files}

Actual upstream diff:
```diff
{changed_diff}
```

Lite rationale:
{rationale}

Lite delta:
{delta}

Lite invariants:
- skills/using-superpowers must remain omitted.
- Clear implementation requests must proceed without routine design, spec, or plan approval.
- Inline execution remains the default.
- Multi-agent implementation requires explicit user request or at least three substantial independent workstreams with clear benefit.
- Genuine safety and permission boundaries remain intact.
- Existing Lite artifacts and namespaces remain compatible.
- New upstream bug fixes, safety improvements, and useful workflow improvements should be retained unless they conflict with an explicit Lite invariant.
- Do not discard upstream changes merely because they require a thoughtful merge.

Verification commands:
{commands}
"""


def _run_json(command: Sequence[str]) -> Any:
    completed = subprocess.run([str(part) for part in command], check=True, text=True, capture_output=True)
    return json.loads(completed.stdout)


def _git_text(args: Sequence[str], cwd: Path) -> str:
    completed = subprocess.run(["git", *args], cwd=cwd, check=True, text=True, capture_output=True)
    return completed.stdout


def _selector_result(selector_bin: Path, override_model: str | None, override_effort: str | None) -> dict[str, Any]:
    command = [str(selector_bin)]
    if override_model and override_effort:
        command.extend(["--override-model", override_model, "--override-effort", override_effort])
    completed = subprocess.run(command, check=True, text=True, capture_output=True)
    if completed.stderr:
        print(completed.stderr, file=sys.stderr, end="")
    return json.loads(completed.stdout)


def _default_verification_commands() -> list[str]:
    return [
        "python3 -m unittest discover -s tests -v",
        "python3 scripts/upstream_sync.py validate-invariants",
        "python3 /home/ubuntu/.codex/skills/.system/plugin-creator/scripts/validate_plugin.py .",
    ]


def _run_verification_commands(worktree: Path, runner: CommandRecorder | SubprocessRunner) -> list[str]:
    commands = _default_verification_commands()
    for command in commands:
        runner.run(["bash", "-lc", command], cwd=worktree)
    return commands


def _plugin_version(worktree: Path) -> str:
    manifest = json.loads((worktree / ".codex-plugin" / "plugin.json").read_text(encoding="utf-8"))
    version = manifest.get("version")
    if not isinstance(version, str) or not version:
        raise RuntimeError("plugin manifest has no version")
    return version


def _bump_cachebuster(worktree: Path, runner: CommandRecorder | SubprocessRunner) -> str:
    helper_root = Path(os.environ.get("PLUGIN_CREATOR_ROOT", "/home/ubuntu/.codex/skills/.system/plugin-creator"))
    helper = helper_root / "scripts" / "update_plugin_cachebuster.py"
    if not helper.is_file():
        raise RuntimeError(f"missing plugin cachebuster helper: {helper}")
    runner.run(["python3", str(helper), str(worktree)], cwd=worktree)
    return _plugin_version(worktree)


def build_pr_body(
    *,
    old_tag: str,
    old_sha: str,
    new_tag: str,
    new_sha: str,
    release_notes: str,
    mechanical_files: list[str],
    codex_files: list[str],
    omitted_files: list[str],
    model: str,
    effort: str,
    selection: dict[str, Any] | None,
    verification_commands: list[str],
) -> str:
    selection = selection or {}
    def bullet(items: list[str]) -> str:
        return "\n".join(f"- `{item}`" for item in items) if items else "- None"

    return f"""## Upstream Sync

Previous upstream: `{old_tag}` (`{old_sha}`)
New upstream: `{new_tag}` (`{new_sha}`)

## Upstream Release Summary

{release_notes or "No release notes were available."}

## Files Copied Mechanically

{bullet(mechanical_files)}

## Files Merged By Codex

{bullet(codex_files)}

## Lite-Specific Decisions

- `skills/using-superpowers` remains omitted.
- Inline execution remains the default.
- Multi-agent implementation still requires an explicit request or at least three substantial independent workstreams with clear benefit.

## DRadar Selection

- model: `{model}`
- effort: `{effort}`
- mode: `{selection.get("mode", "explicit")}`
- IQ: `{selection.get("iq")}`
- valid tasks: `{selection.get("valid_tasks")}`
- snapshot: `{selection.get("source_timestamp")}`

## Verification

{bullet(verification_commands)}

## Intentionally Omitted Upstream Changes

{bullet(omitted_files)}
"""


def _prepare_update_branch(worktree: Path, branch: str) -> None:
    if not branch.startswith("automation/sync-superpowers-"):
        raise ValueError("update branch must start with automation/sync-superpowers-")
    subprocess.run(["git", "fetch", "origin"], cwd=worktree, check=True)
    if _git_exists(["show-ref", "--verify", f"refs/remotes/origin/{branch}"], worktree):
        subprocess.run(["git", "switch", "-C", branch, f"origin/{branch}"], cwd=worktree, check=True)
    elif _git_exists(["show-ref", "--verify", f"refs/heads/{branch}"], worktree):
        subprocess.run(["git", "switch", branch], cwd=worktree, check=True)
    else:
        subprocess.run(["git", "switch", "-c", branch], cwd=worktree, check=True)


def run_update_orchestration(
    *,
    worktree: Path,
    old_tag: str,
    old_sha: str,
    new_tag: str,
    new_sha: str,
    release_notes: str,
    selector_bin: Path | None = None,
    codex_bin: Path | str = "codex",
    dry_run: bool,
    command_runner: CommandRecorder | SubprocessRunner | None = None,
    changed_files: list[str] | None = None,
    changed_diff: str | None = None,
    model: str | None = None,
    effort: str | None = None,
    override_model: str | None = None,
    override_effort: str | None = None,
    channel: str = "stable",
    lock_file: Path | None = None,
    branch: str | None = None,
) -> dict[str, Any]:
    runner = command_runner or SubprocessRunner()
    selected: dict[str, Any] | None = None
    if selector_bin is not None:
        selected = _selector_result(selector_bin, override_model, override_effort)
        model = str(selected["model"])
        effort = str(selected["effort"])
    if not model or not effort:
        raise ValueError("model and effort are required when selector_bin is not provided")
    validate_model_effort(model, effort)

    if changed_files is None:
        changed_files = _git_text(["diff", "--name-only", f"{old_sha}..{new_sha}"], worktree).splitlines()
    if changed_diff is None:
        changed_diff = _git_text(["diff", f"{old_sha}..{new_sha}", "--", *changed_files], worktree)
        merge_plan = apply_mechanical_updates(
            worktree=worktree,
            old_sha=old_sha,
            new_sha=new_sha,
            changed_files=changed_files,
        )
    else:
        merge_plan = MergePlan(mechanical=[], codex=changed_files, omitted=[])

    prompt = build_codex_prompt(
        worktree=worktree,
        old_tag=old_tag,
        old_sha=old_sha,
        new_tag=new_tag,
        new_sha=new_sha,
        release_notes=release_notes,
        changed_files=changed_files,
        changed_diff=changed_diff,
        verification_commands=_default_verification_commands(),
    )
    if merge_plan.codex:
        subprocess.run(
            codex_exec_args(codex_bin, model, effort, worktree),
            input=prompt,
            text=True,
            check=True,
        )

    if not dry_run:
        lite_version = _bump_cachebuster(worktree, runner)
        if lock_file is not None:
            previous = load_lock(lock_file)
            write_lock(
                lock_file,
                previous=previous,
                release=ReleaseInfo(channel=channel, tag=new_tag, sha=new_sha, notes=release_notes),
                lite_version=lite_version,
            )
        verification_commands = _run_verification_commands(worktree, runner)
        runner.run(["git", "add", "-A"], cwd=worktree)
        runner.run(["git", "commit", "-m", f"sync: update Superpowers to {new_tag}"], cwd=worktree)
        branch = branch or update_branch_for_tag(new_tag)
        runner.run(["git", "push", "-u", "origin", branch], cwd=worktree)
        body = build_pr_body(
            old_tag=old_tag,
            old_sha=old_sha,
            new_tag=new_tag,
            new_sha=new_sha,
            release_notes=release_notes,
            mechanical_files=merge_plan.mechanical,
            codex_files=merge_plan.codex,
            omitted_files=merge_plan.omitted,
            model=model,
            effort=effort,
            selection=selected,
            verification_commands=verification_commands,
        )
        body_file = Path(os.environ.get("RUNNER_TEMP", tempfile.gettempdir())) / f"superpowers-lite-{new_tag}-pr.md"
        body_file.write_text(body, encoding="utf-8")
        runner.run(
            [
                "gh",
                "pr",
                "create",
                "--draft",
                "--title",
                f"Sync Superpowers {new_tag}",
                "--body-file",
                str(body_file),
                "--head",
                branch,
            ],
            cwd=worktree,
        )

    return {
        "model": model,
        "effort": effort,
        "dry_run": dry_run,
        "changed_files": changed_files,
        "mechanical_files": merge_plan.mechanical,
        "codex_files": merge_plan.codex,
        "omitted_files": merge_plan.omitted,
    }


def validate_invariants(root: Path) -> None:
    if (root / "skills" / "using-superpowers").exists():
        raise SystemExit("Lite invariant failed: skills/using-superpowers exists")
    manifest = json.loads((root / ".codex-plugin" / "plugin.json").read_text(encoding="utf-8"))
    if manifest.get("name") != "superpowers-lite":
        raise SystemExit("Lite invariant failed: plugin name must be superpowers-lite")
    if manifest.get("skills") != "./skills/":
        raise SystemExit("Lite invariant failed: plugin skills path must be ./skills/")


def _write_github_outputs(result: DetectionResult) -> None:
    output = os.environ.get("GITHUB_OUTPUT")
    if not output:
        return
    lines = []
    for key, value in asdict(result).items():
        if isinstance(value, bool):
            rendered = "true" if value else "false"
        elif value is None:
            rendered = ""
        else:
            rendered = str(value)
        lines.append(f"{key}={rendered}")
    with Path(output).open("a", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")


def _cmd_detect(args: argparse.Namespace) -> int:
    lock = load_lock(Path(args.lock_file))
    channel = args.channel or lock.channel
    api = GitHubApi(token=os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN"))
    release = resolve_channel(api, channel)
    branch = update_branch_for_tag(release.tag)
    existing_update = api.existing_update_pr(branch) or api.existing_update_branch(branch)
    result = detect_update(lock, release, existing_update)
    if args.github_output:
        _write_github_outputs(result)
    print(json.dumps(asdict(result), indent=2, sort_keys=True))
    return 0


def _cmd_update(args: argparse.Namespace) -> int:
    release_notes = args.release_notes or ""
    if args.release_notes_file:
        release_notes = Path(args.release_notes_file).read_text(encoding="utf-8")
    selector_bin = Path(args.selector_bin) if args.selector_bin else None
    worktree = Path(args.worktree).resolve()
    branch = args.branch or update_branch_for_tag(args.new_tag)
    if not args.dry_run:
        _prepare_update_branch(worktree, branch)
    verify_ref_sha(worktree, args.old_tag, args.old_sha)
    verify_ref_sha(worktree, args.new_tag, args.new_sha)
    result = run_update_orchestration(
        worktree=worktree,
        old_tag=args.old_tag,
        old_sha=args.old_sha,
        new_tag=args.new_tag,
        new_sha=args.new_sha,
        release_notes=release_notes,
        selector_bin=selector_bin,
        codex_bin=args.codex_bin,
        dry_run=args.dry_run,
        model=args.model,
        effort=args.effort,
        override_model=args.override_model,
        override_effort=args.override_effort,
        channel=args.channel,
        lock_file=worktree / args.lock_file,
        branch=branch,
    )
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0


def _cmd_validate_invariants(_args: argparse.Namespace) -> int:
    validate_invariants(Path.cwd())
    print("Lite invariants passed")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Superpowers Lite upstream sync automation.")
    subparsers = parser.add_subparsers(dest="command", required=True)

    detect = subparsers.add_parser("detect")
    detect.add_argument("--lock-file", default="upstream.lock.json")
    detect.add_argument("--channel", choices=sorted(VALID_CHANNELS))
    detect.add_argument("--github-output", action="store_true")
    detect.set_defaults(func=_cmd_detect)

    update = subparsers.add_parser("update")
    update.add_argument("--worktree", default=".")
    update.add_argument("--old-tag", required=True)
    update.add_argument("--old-sha", required=True)
    update.add_argument("--new-tag", required=True)
    update.add_argument("--new-sha", required=True)
    update.add_argument("--release-notes")
    update.add_argument("--release-notes-file")
    update.add_argument("--selector-bin")
    update.add_argument("--codex-bin", default="codex")
    update.add_argument("--model")
    update.add_argument("--effort")
    update.add_argument("--override-model")
    update.add_argument("--override-effort")
    update.add_argument("--dry-run", action="store_true")
    update.add_argument("--branch")
    update.add_argument("--lock-file", default="upstream.lock.json")
    update.add_argument("--channel", choices=sorted(VALID_CHANNELS), default="stable")
    update.set_defaults(func=_cmd_update)

    invariants = subparsers.add_parser("validate-invariants")
    invariants.set_defaults(func=_cmd_validate_invariants)

    args = parser.parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    raise SystemExit(main())
