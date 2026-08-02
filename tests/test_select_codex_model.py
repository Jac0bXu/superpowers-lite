from __future__ import annotations

import io
import json
import unittest
from contextlib import redirect_stderr, redirect_stdout
from datetime import datetime, timezone
from unittest.mock import patch

from scripts import select_codex_model


NOW = datetime(2026, 8, 1, 18, 0, tzinfo=timezone.utc)


def payload(results, generated_at="2026-08-01T17:30:00+00:00"):
    combos = [
        {"model": model, "effort": effort}
        for model, effort in results
    ]
    task_ids = sorted({
        task_id
        for per_task in results.values()
        for task_id in per_task
    })
    cells = {}
    for (model, effort), per_task in results.items():
        for task_id, passed in per_task.items():
            cells[f"{task_id}|{model}|{effort}"] = {
                "ran_by": [{"passed": passed, "graded_at": generated_at}]
            }
    return {
        "schema": 1,
        "combos": combos,
        "tasks": [{"id": task_id} for task_id in task_ids],
        "cells": cells,
        "baseline_generated_at": generated_at,
    }


class SelectionTests(unittest.TestCase):
    def test_selects_highest_iq_model_and_effort_pair(self):
        data = payload({
            ("gpt-5.6-sol", "xhigh"): {"a": True, "b": False},
            ("gpt-5.6-terra", "ultra"): {"a": True, "b": True},
        })

        selected = select_codex_model.select_from_payload(
            data,
            now=NOW,
            max_age_seconds=21600,
        )

        self.assertEqual(selected.model, "gpt-5.6-terra")
        self.assertEqual(selected.effort, "ultra")
        self.assertEqual(selected.iq, 150.0)
        self.assertEqual(selected.valid_tasks, 2)

    def test_tied_iq_prefers_greater_valid_task_count(self):
        data = payload({
            ("gpt-5.6-sol", "high"): {"a": True},
            ("gpt-5.6-terra", "high"): {"a": True, "b": True},
        })

        selected = select_codex_model.select_from_payload(
            data,
            now=NOW,
            max_age_seconds=21600,
        )

        self.assertEqual(selected.model, "gpt-5.6-terra")
        self.assertEqual(selected.valid_tasks, 2)

    def test_stale_snapshot_fails_closed(self):
        data = payload(
            {("gpt-5.6-terra", "high"): {"a": True}},
            generated_at="2026-08-01T10:00:00+00:00",
        )

        with self.assertRaisesRegex(select_codex_model.SelectionError, "stale"):
            select_codex_model.select_from_payload(
                data,
                now=NOW,
                max_age_seconds=21600,
            )

    def test_malformed_schema_fails_closed(self):
        with self.assertRaisesRegex(select_codex_model.SelectionError, "schema"):
            select_codex_model.select_from_payload(
                {"schema": 1, "baseline_generated_at": "2026-08-01T17:30:00+00:00"},
                now=NOW,
                max_age_seconds=21600,
            )

    def test_safe_override_validation_rejects_shell_tokens(self):
        with self.assertRaisesRegex(ValueError, "invalid"):
            select_codex_model.validate_safe_model_effort("gpt-5.6-sol;rm", "high")

    def test_cli_override_does_not_fetch_dradar(self):
        output = io.StringIO()
        errors = io.StringIO()

        with patch.object(select_codex_model, "fetch_payload", side_effect=AssertionError("fetch")):
            with redirect_stdout(output), redirect_stderr(errors):
                returncode = select_codex_model.main([
                    "--override-model",
                    "gpt-5.6-sol",
                    "--override-effort",
                    "xhigh",
                ])

        result = json.loads(output.getvalue())
        self.assertEqual(returncode, 0)
        self.assertEqual(result["mode"], "override")
        self.assertEqual(result["model"], "gpt-5.6-sol")
        self.assertEqual(result["effort"], "xhigh")
        self.assertIn("model=gpt-5.6-sol", errors.getvalue())
        self.assertNotIn("token", errors.getvalue().lower())


if __name__ == "__main__":
    unittest.main()
