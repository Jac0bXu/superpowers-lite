---
name: brainstorming
description: Use when the user explicitly asks to brainstorm, compare approaches, explore a product idea, or create a design before implementation.
---

# Brainstorming Without Approval Gates

## Overview

Turn an uncertain idea into a clear direction without making routine implementation wait for ceremonial approval. Clarify what materially matters, recommend an approach, and continue according to the user's requested outcome.

## Workflow

1. Inspect the relevant project context.
2. Ask a question only when the answer cannot be safely inferred and would materially change the result.
3. When meaningful alternatives exist, present two or three approaches with trade-offs and a recommendation.
4. State the selected design at a level proportional to the task.
5. Follow the user's requested outcome:
   - If they requested brainstorming or a design only, return it and stop.
   - If they requested implementation, proceed with the recommended design immediately.
   - Write a durable spec only when requested or when it materially helps future project work.

## No Routine Approval Ceremony

Do not require the user to approve a design, approve a written spec, or choose an execution workflow before starting requested implementation. A plan or design is an engineering aid, not an authorization boundary.

Stop only when a missing decision would materially change the result, the action is destructive or externally consequential, required access is unavailable, or the user requested review before implementation.

Runtime permission prompts for network access, destructive operations, credentials, or writes outside the workspace remain governed by Codex safety policy.

## Quick Reference

| User request | Action |
|---|---|
| "Brainstorm options" | Compare approaches and recommend; do not implement |
| "Design and build" | Choose the best supported design and implement |
| Clear, routine change | Implement without invoking this skill |
| Material ambiguity | Ask the smallest blocking question |

## Example

User: "Add a `--json` flag. The output shape is documented; implement it now."

Inspect the CLI and tests, state the chosen wiring in one sentence if useful, implement it, and verify it. Do not create a design-review checkpoint.

## Common Mistakes

- Treating every implementation request as a brainstorming request.
- Asking the user to approve information they already supplied.
- Writing a specification for a tiny change by default.
- Confusing plan approval with runtime safety approval.
