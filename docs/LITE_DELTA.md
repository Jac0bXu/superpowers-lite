# Superpowers Lite Delta

This repository tracks upstream Superpowers at `v6.2.0` (`3dcbd5c4b48e02263fbf4a3c01e3fe4f81d584d9`) and keeps a narrower Codex plugin distribution.

## Intentional Divergences

| Upstream area | Lite change | Reason | Invariant |
| --- | --- | --- | --- |
| `skills/using-superpowers` | Omitted. | The universal startup enforcer is the source of routine approval gates after the user has already requested implementation. | `skills/using-superpowers` must remain absent. |
| `skills/brainstorming/SKILL.md` | Trigger narrowed to explicit brainstorming, comparison, exploration, or design requests. Mandatory design/spec approval gates removed. | Clear implementation requests should proceed without a design ceremony. | Brainstorming remains available when genuinely requested or materially useful. |
| `skills/writing-plans/SKILL.md` | Plan handoff no longer asks the user to choose execution mode when implementation was requested. | A plan is an engineering aid, not a separate authorization boundary. | Plan-only requests stop after the plan; implementation requests continue inline by default. |
| `skills/executing-plans/SKILL.md` | Inline execution is the default route. | Most local development tasks are faster and clearer in one session. | Never start implementation on main/master without explicit consent; stop for real blockers. |
| `skills/subagent-driven-development/SKILL.md` | Automatic multi-agent routing requires explicit request or at least three substantial independent workstreams with clear benefit. | Two small independent tasks do not justify coordination and review overhead. | Multi-agent implementation remains available for genuinely parallel work. |
| `skills/dispatching-parallel-agents/SKILL.md` | Routing text follows the same explicit-or-three-workstream threshold. | Keeps all multi-agent entry points consistent. | Do not auto-dispatch for small or merely two-part work. |
| `skills/systematic-debugging/SKILL.md` | Namespace references point at `superpowers-lite`; process remains retained. | Preserve debugging rigor while keeping plugin names compatible. | Root-cause debugging and evidence gates remain intact. |
| `skills/writing-skills/SKILL.md` and related docs | Namespace references point at `superpowers-lite`; subagent testing text follows Lite routing. | Preserve skill-authoring workflow without reintroducing full Superpowers gates. | Skill quality checks remain intact. |
| `skills/*/agents/openai.yaml` | Added Codex plugin agent metadata files. | The personal Lite plugin exposes skills through Codex's local plugin surface. | Metadata must not change behavioral gates. |
| Root plugin metadata | `.codex-plugin/plugin.json`, Lite README, TESTING notes, upstream lock, workflows, and scripts are Lite-specific. | This repository is the Lite distribution and automation home, not a full upstream mirror. | Existing Lite artifacts and namespaces remain compatible. |

## Retained Upstream Skill Files

Every retained upstream skill file is accounted for here. Files under `skills/*/agents/openai.yaml` are Lite plugin metadata and are intentionally not upstream-retained files.

```text
skills/brainstorming/SKILL.md
skills/brainstorming/scripts/frame-template.html
skills/brainstorming/scripts/helper.js
skills/brainstorming/scripts/server.cjs
skills/brainstorming/scripts/start-server.sh
skills/brainstorming/scripts/stop-server.sh
skills/brainstorming/spec-document-reviewer-prompt.md
skills/brainstorming/visual-companion.md
skills/dispatching-parallel-agents/SKILL.md
skills/executing-plans/SKILL.md
skills/finishing-a-development-branch/SKILL.md
skills/receiving-code-review/SKILL.md
skills/requesting-code-review/SKILL.md
skills/requesting-code-review/code-reviewer.md
skills/subagent-driven-development/SKILL.md
skills/subagent-driven-development/implementer-prompt.md
skills/subagent-driven-development/re-review-prompt.md
skills/subagent-driven-development/scripts/review-package
skills/subagent-driven-development/scripts/sdd-workspace
skills/subagent-driven-development/scripts/task-brief
skills/subagent-driven-development/task-reviewer-prompt.md
skills/systematic-debugging/CREATION-LOG.md
skills/systematic-debugging/SKILL.md
skills/systematic-debugging/condition-based-waiting-example.ts
skills/systematic-debugging/condition-based-waiting.md
skills/systematic-debugging/defense-in-depth.md
skills/systematic-debugging/find-polluter.sh
skills/systematic-debugging/root-cause-tracing.md
skills/systematic-debugging/test-academic.md
skills/systematic-debugging/test-pressure-1.md
skills/systematic-debugging/test-pressure-2.md
skills/systematic-debugging/test-pressure-3.md
skills/test-driven-development/SKILL.md
skills/test-driven-development/writing-good-tests.md
skills/using-git-worktrees/SKILL.md
skills/verification-before-completion/SKILL.md
skills/writing-plans/SKILL.md
skills/writing-plans/plan-document-reviewer-prompt.md
skills/writing-skills/SKILL.md
skills/writing-skills/anthropic-best-practices.md
skills/writing-skills/examples/CLAUDE_MD_TESTING.md
skills/writing-skills/graphviz-conventions.dot
skills/writing-skills/persuasion-principles.md
skills/writing-skills/render-graphs.js
skills/writing-skills/testing-skills-with-subagents.md
```

## Omitted Upstream Skill Files

`skills/using-superpowers` and all of its references are omitted. This is intentional because that startup enforcer requires universal skill invocation and is the main source of approval ceremony in normal implementation work.

## Merge Policy

Stable upstream releases are the default tracking channel. Manual runs may select the `main` channel for testing. New upstream bug fixes, safety improvements, and useful workflow improvements should be retained unless they conflict with the Lite invariants above.

When an upstream change overlaps a Lite-modified file, the automation must provide Codex with the old and new upstream SHAs, release notes, changed files and diffs, this rationale, this delta, Lite invariants, and verification commands. It must not discard upstream changes just because they require a thoughtful merge.
