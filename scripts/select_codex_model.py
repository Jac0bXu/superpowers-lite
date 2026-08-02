#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import re
import sys
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from fractions import Fraction
from typing import Any
from urllib.parse import urlparse
from urllib.request import Request, urlopen


DEFAULT_URL = "https://codexradar.com/api/intelligence-efficiency"
DEFAULT_MAX_AGE_SECONDS = 21600
DEFAULT_TIMEOUT_SECONDS = 8
SAFE_VALUE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")
VALID_EFFORTS = {"low", "medium", "high", "xhigh", "max", "ultra"}


class SelectionError(ValueError):
    """Raised when DRadar data is unsafe, stale, or unusable."""


@dataclass(frozen=True)
class Selection:
    mode: str
    model: str
    effort: str
    iq: float | None
    valid_tasks: int
    source_timestamp: str | None

    def to_json(self) -> dict[str, Any]:
        return asdict(self)


def validate_safe_model_effort(model: str, effort: str) -> None:
    if not isinstance(model, str) or SAFE_VALUE.fullmatch(model) is None:
        raise ValueError("invalid model")
    if effort not in VALID_EFFORTS:
        raise ValueError("invalid effort")


def fetch_payload(url: str, timeout_seconds: int = DEFAULT_TIMEOUT_SECONDS) -> dict[str, Any]:
    parsed = urlparse(url)
    if parsed.scheme != "https" or not parsed.netloc:
        raise ValueError("DRadar URL must be HTTPS")
    if parsed.username or parsed.password:
        raise ValueError("DRadar URL must not contain credentials")
    request = Request(
        url,
        headers={
            "Accept": "application/json",
            "User-Agent": "superpowers-lite-updater/1",
        },
    )
    with urlopen(request, timeout=timeout_seconds) as response:
        payload = json.load(response)
    if not isinstance(payload, dict):
        raise SelectionError("DRadar response root must be an object")
    return payload


def _timestamp(value: object) -> datetime:
    if not isinstance(value, str):
        raise SelectionError("DRadar source timestamp is missing")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise SelectionError("DRadar source timestamp is invalid") from exc
    if parsed.tzinfo is None:
        raise SelectionError("DRadar source timestamp has no timezone")
    return parsed.astimezone(timezone.utc)


def _fresh_source(payload: dict[str, Any], now: datetime, max_age_seconds: int) -> datetime:
    source = _timestamp(payload.get("baseline_generated_at"))
    age = (now.astimezone(timezone.utc) - source).total_seconds()
    if age < -300:
        raise SelectionError("DRadar snapshot is more than 300 seconds in the future")
    if age > max_age_seconds:
        raise SelectionError(f"DRadar snapshot is stale ({int(age)} seconds old)")
    return source


def _task_ids(tasks: object) -> list[str]:
    if not isinstance(tasks, list):
        raise SelectionError("DRadar response has an invalid schema")
    ids = [
        task.get("id")
        for task in tasks
        if isinstance(task, dict) and isinstance(task.get("id"), str)
    ]
    if not ids:
        raise SelectionError("DRadar response has no tasks")
    return ids


def _first_bool_result(cell: object) -> bool | None:
    runners = cell.get("ran_by") if isinstance(cell, dict) else None
    runner = runners[0] if isinstance(runners, list) and runners else None
    result = runner.get("passed") if isinstance(runner, dict) else None
    return result if isinstance(result, bool) else None


def select_from_payload(
    payload: dict[str, Any],
    *,
    now: datetime,
    max_age_seconds: int,
) -> Selection:
    if payload.get("schema") != 1:
        raise SelectionError("DRadar response has an unsupported schema")
    source = _fresh_source(payload, now, max_age_seconds)
    combos = payload.get("combos")
    cells = payload.get("cells")
    if not isinstance(combos, list) or not isinstance(cells, dict):
        raise SelectionError("DRadar response has an invalid schema")
    task_ids = _task_ids(payload.get("tasks"))

    candidates: list[tuple[Fraction, int, str, str, int]] = []
    for combo in combos:
        if not isinstance(combo, dict):
            continue
        model = combo.get("model")
        effort = combo.get("effort")
        if not isinstance(model, str) or not isinstance(effort, str):
            continue
        try:
            validate_safe_model_effort(model, effort)
        except ValueError:
            continue
        passed = 0
        valid = 0
        for task_id in task_ids:
            result = _first_bool_result(cells.get(f"{task_id}|{model}|{effort}"))
            if result is not None:
                valid += 1
                passed += int(result)
        if valid:
            candidates.append((Fraction(passed, valid), valid, model, effort, passed))

    if not candidates:
        raise SelectionError("DRadar response has no scored safe model configurations")

    candidates.sort(key=lambda item: (-item[0], -item[1], item[2], item[3]))
    ratio, valid, model, effort, _passed = candidates[0]
    return Selection(
        mode="dradar",
        model=model,
        effort=effort,
        iq=float(ratio * 150),
        valid_tasks=valid,
        source_timestamp=source.isoformat(),
    )


def _log_selection(selection: Selection) -> None:
    print(
        "DRadar selection "
        f"mode={selection.mode} model={selection.model} effort={selection.effort} "
        f"iq={selection.iq} valid_tasks={selection.valid_tasks} "
        f"snapshot={selection.source_timestamp}",
        file=sys.stderr,
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Select a Codex model from DRadar.")
    parser.add_argument("--url", default=DEFAULT_URL)
    parser.add_argument("--timeout-seconds", type=int, default=DEFAULT_TIMEOUT_SECONDS)
    parser.add_argument("--max-age-seconds", type=int, default=DEFAULT_MAX_AGE_SECONDS)
    parser.add_argument("--override-model")
    parser.add_argument("--override-effort")
    args = parser.parse_args(argv)

    if args.timeout_seconds <= 0:
        parser.error("--timeout-seconds must be positive")
    if args.max_age_seconds <= 0:
        parser.error("--max-age-seconds must be positive")
    if bool(args.override_model) != bool(args.override_effort):
        parser.error("--override-model and --override-effort must be supplied together")

    try:
        if args.override_model and args.override_effort:
            validate_safe_model_effort(args.override_model, args.override_effort)
            selection = Selection(
                mode="override",
                model=args.override_model,
                effort=args.override_effort,
                iq=None,
                valid_tasks=0,
                source_timestamp=None,
            )
        else:
            payload = fetch_payload(args.url, timeout_seconds=args.timeout_seconds)
            selection = select_from_payload(
                payload,
                now=datetime.now(timezone.utc),
                max_age_seconds=args.max_age_seconds,
            )
    except Exception as exc:
        print(f"DRadar selection failed: {exc}", file=sys.stderr)
        return 1

    _log_selection(selection)
    json.dump(selection.to_json(), sys.stdout, separators=(",", ":"))
    sys.stdout.write("\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
