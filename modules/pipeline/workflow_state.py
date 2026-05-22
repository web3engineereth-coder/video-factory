from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Any


def now_iso() -> str:
    return datetime.now().isoformat()


def write_json(path: Path, payload: object) -> None:
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def read_json(path: Path, default: Any = None) -> Any:
    if not path.exists():
        return {} if default is None else default
    return json.loads(path.read_text(encoding="utf-8"))


def default_step_state(step_key: str, step_type: str, expected_outputs: list[str] | None = None) -> dict[str, Any]:
    return {
        "step_key": step_key,
        "step_type": step_type,
        "status": "pending",
        "child_run_id": "",
        "started_at": "",
        "finished_at": "",
        "reused": False,
        "skipped": False,
        "error": "",
        "expected_outputs": expected_outputs or [],
        "actual_outputs": {},
    }


def initialize_workflow_state(
    path: Path,
    *,
    workflow_run_id: str,
    workflow_key: str,
    project: str,
    episode: str,
    steps: list[dict[str, Any]],
) -> dict[str, Any]:
    payload = {
        "workflow_run_id": workflow_run_id,
        "workflow_key": workflow_key,
        "project": project,
        "episode": episode,
        "status": "pending",
        "started_at": now_iso(),
        "finished_at": "",
        "updated_at": now_iso(),
        "steps": {},
    }
    for step in steps:
        step_key = str(step.get("step_key", ""))
        step_type = str(step.get("type", ""))
        expected_outputs = step.get("expected_outputs")
        if not isinstance(expected_outputs, list):
            expected_outputs = []
        payload["steps"][step_key] = default_step_state(step_key, step_type, [str(item) for item in expected_outputs])
    write_json(path, payload)
    return payload


def initialize_child_runs(path: Path) -> dict[str, Any]:
    payload: dict[str, Any] = {}
    write_json(path, payload)
    return payload


def update_child_runs(path: Path, step_key: str, payload: dict) -> dict:
    current = read_json(path, {})
    current[step_key] = payload
    write_json(path, current)
    return current


def set_workflow_status(path: Path, status: str, *, finished: bool = False) -> dict[str, Any]:
    current = read_json(path, {})
    current["status"] = status
    current["updated_at"] = now_iso()
    if finished:
        current["finished_at"] = now_iso()
    write_json(path, current)
    return current


def mark_step_running(path: Path, step_key: str) -> dict[str, Any]:
    current = read_json(path, {})
    steps = current.setdefault("steps", {})
    step = steps.setdefault(step_key, default_step_state(step_key, "unknown"))
    step["status"] = "running"
    step["started_at"] = step.get("started_at") or now_iso()
    step["finished_at"] = ""
    step["reused"] = False
    step["skipped"] = False
    step["error"] = ""
    current["status"] = "running"
    current["updated_at"] = now_iso()
    write_json(path, current)
    return current


def mark_step_result(
    path: Path,
    *,
    step_key: str,
    step_type: str,
    status: str,
    child_run_id: str | None,
    reused: bool,
    skipped: bool,
    error: str,
    expected_outputs: list[str],
    actual_outputs: dict[str, Any],
) -> dict[str, Any]:
    current = read_json(path, {})
    steps = current.setdefault("steps", {})
    step = steps.setdefault(step_key, default_step_state(step_key, step_type, expected_outputs))
    step["step_key"] = step_key
    step["step_type"] = step_type
    step["status"] = status
    step["child_run_id"] = child_run_id or ""
    step["started_at"] = step.get("started_at") or now_iso()
    step["finished_at"] = now_iso()
    step["reused"] = bool(reused)
    step["skipped"] = bool(skipped)
    step["error"] = error
    step["expected_outputs"] = expected_outputs
    step["actual_outputs"] = actual_outputs
    current["updated_at"] = now_iso()
    write_json(path, current)
    return current
