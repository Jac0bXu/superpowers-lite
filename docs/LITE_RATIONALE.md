# Superpowers Lite Rationale

Superpowers Lite exists because the full Superpowers workflow is too cautious for this user's normal development workflow.

Full Superpowers slows the user down by requiring brainstorming, design, or plan approval after implementation has already been requested. It also tends to push multi-agent implementation for work that is small enough to execute inline.

Lite preserves:

- systematic debugging;
- test-driven development;
- verification before completion;
- code review;
- worktree safety;
- implementation planning when it is genuinely useful;
- genuine safety, permission, destructive-operation, failing-test, and branch-integration gates.

Lite changes or omits:

- the universal using-superpowers startup enforcer;
- routine design/spec/plan approval ceremonies;
- repeated requests to approve an already-authorized implementation;
- automatic multi-agent execution for small or merely two-part tasks.

Inline execution is the default. Multi-agent implementation is used only when explicitly requested or when there are at least three substantial, independent workstreams with a clear coordination benefit.

The invariant is lower ceremony, not lower engineering discipline. Runtime permission prompts, destructive-operation checks, credential gates, failing-test gates, and branch-integration checks remain intact.
