from __future__ import annotations

import argparse
import json
from pathlib import Path

from .path_resolver import get_storage_runs_dir
from .workflow_state import read_json, write_json


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Inspect workflow run status and resumability.")
    subparsers = parser.add_subparsers(dest="command", required=True)
    inspect_parser = subparsers.add_parser("inspect", help="Inspect one workflow run.")
    inspect_parser.add_argument("--workflow-run-id", required=True)
    return parser.parse_args(argv)


def validate_outputs(outputs: dict) -> tuple[dict[str, bool], list[str]]:
    checks: dict[str, bool] = {}
    missing: list[str] = []
    run_id_keys = {"baseline_yolo_run", "player_v1_yolo_run", "compare_run"}
    for key, value in outputs.items():
        if not value:
            checks[key] = False
            missing.append(key)
            continue
        if key in run_id_keys:
            exists = (get_storage_runs_dir() / str(value)).exists()
        else:
            exists = Path(str(value)).exists()
        checks[key] = exists
        if not exists:
            missing.append(key)
    return checks, missing


def build_report(
    path: Path,
    *,
    workflow_run_id: str,
    manifest: dict,
    state: dict,
    children: dict,
    output_checks: dict[str, bool],
    can_resume: bool,
    can_enter_next_stage: bool,
) -> None:
    lines = [
        "# Workflow Inspect Report",
        "",
        f"- workflow_run_id: `{workflow_run_id}`",
        f"- project: `{manifest.get('project', '')}`",
        f"- episode: `{manifest.get('episode', '')}`",
        f"- workflow_key: `{manifest.get('inputs', {}).get('workflow_key', '')}`",
        "",
        "## Step Status",
        "",
        "| step_key | status | child_run_id | reused | outputs_ok |",
        "| --- | --- | --- | --- | --- |",
    ]
    for step_key, step in state.get("steps", {}).items():
        actual_outputs = step.get("actual_outputs", {})
        outputs_ok = all(Path(str(value)).exists() for value in actual_outputs.values()) if actual_outputs else False
        lines.append(
            f"| {step_key} | {step.get('status', '')} | {step.get('child_run_id', '')} | {step.get('reused', False)} | {outputs_ok} |"
        )
    lines.extend(["", "## Output Checks", ""])
    for key, ok in output_checks.items():
        lines.append(f"- `{key}`: `{'yes' if ok else 'no'}`")
    lines.extend(
        [
            "",
            "## Summary",
            "",
            f"- final vertical_stack_compare exists: `{'yes' if output_checks.get('vertical_stack_compare', False) else 'no'}`",
            f"- workflow can resume: `{'yes' if can_resume else 'no'}`",
            f"- workflow can enter next stage: `{'yes' if can_enter_next_stage else 'no'}`",
        ]
    )
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def inspect_workflow(workflow_run_id: str) -> int:
    run_dir = get_storage_runs_dir() / workflow_run_id
    if not run_dir.is_dir():
        raise SystemExit(f"workflow run not found: {run_dir}")
    manifest = read_json(run_dir / "manifest.json", {})
    state = read_json(run_dir / "workflow_state.json", {})
    children = read_json(run_dir / "child_runs.json", {})
    outputs = read_json(run_dir / "outputs.json", {})
    output_checks, missing = validate_outputs(outputs)
    step_statuses = [str(step.get("status", "")) for step in state.get("steps", {}).values()]
    can_resume = any(status in {"failed", "pending", "skipped"} for status in step_statuses)
    can_enter_next_stage = manifest.get("status") == "success" and output_checks.get("vertical_stack_compare", False)

    report_path = run_dir / "reports" / "workflow_inspect_report.md"
    build_report(
        report_path,
        workflow_run_id=workflow_run_id,
        manifest=manifest,
        state=state,
        children=children,
        output_checks=output_checks,
        can_resume=can_resume,
        can_enter_next_stage=can_enter_next_stage,
    )

    payload = {
        "workflow_run_id": workflow_run_id,
        "project": manifest.get("project", ""),
        "episode": manifest.get("episode", ""),
        "workflow_key": manifest.get("inputs", {}).get("workflow_key", ""),
        "step_statuses": state.get("steps", {}),
        "child_runs": children,
        "output_checks": output_checks,
        "final_vertical_stack_compare_exists": output_checks.get("vertical_stack_compare", False),
        "workflow_can_resume": can_resume,
        "workflow_can_enter_next_stage": can_enter_next_stage,
        "report_path": str(report_path),
        "missing_outputs": missing,
    }
    print(json.dumps(payload, ensure_ascii=False, indent=2))
    return 0


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    if args.command == "inspect":
        return inspect_workflow(args.workflow_run_id)
    raise SystemExit(f"Unsupported command: {args.command}")


if __name__ == "__main__":
    raise SystemExit(main())
