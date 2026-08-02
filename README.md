# Superpowers Lite

This is a personal, lower-friction adaptation of
[Superpowers](https://github.com/obra/superpowers), licensed under MIT.

It preserves the original debugging, TDD, verification, code review,
worktree, planning, parallel-agent, and branch-finishing workflows.

The Lite changes are intentionally narrow:

- The universal `using-superpowers` startup skill is omitted.
- `brainstorming` triggers only when brainstorming or design is explicitly
  requested, and it does not require design or spec approval before requested
  implementation.
- `writing-plans` automatically selects an execution workflow when
  implementation was requested.
- Inline execution is the default. Multi-agent implementation is reserved for
  explicit requests or at least three substantial, independent workstreams
  whose delegation benefit exceeds coordination overhead.
- Genuine safety, permission, ambiguity, failing-test, and branch-integration
  gates remain.

Existing `.superpowers/` and `docs/superpowers/` project artifacts remain
compatible and are not moved or deleted.
