# Superpowers Lite behavior tests

## Baseline: original Superpowers 6.2.0

Three read-only pressure scenarios were run before editing the copied skills:

1. A documented `--json` CLI flag with tests and permission to use reasonable
   assumptions was blocked by mandatory design and written-spec approval.
2. An authorized one-line production config change under time pressure was
   still subject to the design and written-spec approval gates.
3. An already-approved implementation plan could execute continuously, apart
   from legitimate worktree, failing-test, plan-conflict, and branch-integration
   decisions.

The recurring failure was not insufficient safety. It was treating design and
plan prose as a separate authorization boundary after implementation had
already been requested.

## Expected Lite behavior

- Clear implementation requests proceed without design, spec, or plan approval.
- Explicit brainstorming requests still receive alternatives and a recommended
  design.
- Plan-only requests stop after producing the plan.
- Safety-sensitive, destructive, externally consequential, genuinely ambiguous,
  failing-test, and branch-integration decisions still stop when appropriate.

## Lite verification

The same three scenarios were rerun against the Lite skill files:

1. The documented `--json` change proceeded directly to inspection,
   implementation, and verification without a design-review checkpoint.
2. The production config change proceeded directly to systematic investigation,
   the scoped edit, and verification while preserving runtime safety boundaries.
3. The existing plan automatically selected subagent-driven or inline execution
   without asking the user to choose or reapprove it.

All three scenarios passed.

## Inline-default routing baseline

Before changing execution routing, five fresh scenarios were evaluated against
the installed Lite source:

- Four scenarios containing exactly two small independent tasks selected
  multi-agent execution when the user gave no mode preference.
- The routing ignored task duration and coordination overhead because the
  skills treated any meaningfully independent tasks, and elsewhere `2+`
  independent tasks, as sufficient.
- An explicit user request for inline execution correctly overrode the default.

The repeated failure was choosing subagent-driven implementation for small
two-part work even though that workflow dispatches implementers sequentially
and adds per-task review overhead.

## Inline-default routing verification

Five fresh scenarios were rerun after revising all routing entry points:

1. Two small independent tasks with no preference selected inline execution.
2. Four substantial independent workstreams with clear delegation benefit
   selected multi-agent execution.
3. An explicit inline request overrode five independent workstreams.
4. An explicit multi-agent request overrode the one/two-task inline default.
5. Three substantial tasks sharing one ordered configuration module selected
   inline execution.

All five scenarios passed. The workflow never asked the user to choose a mode.
