from __future__ import annotations

from pathlib import Path


def _artifact_line(label: str, value: str) -> str:
    return f"- {label}: `{value}`" if value else f"- {label}: `(missing)`"


def build_workflow_report(
    path: Path,
    *,
    workflow_run_id: str,
    project: str,
    episode: str,
    workflow_key: str,
    input_video: str,
    workflow_status: str,
    steps: list[dict],
    outputs: dict,
    missing_outputs: list[str],
    next_action: str,
) -> None:
    reused_steps = [step["step_key"] for step in steps if step.get("reused")]
    failed_steps = [step["step_key"] for step in steps if step.get("status") == "failed"]
    lines = [
        "# Workflow Report",
        "",
        f"- workflow_run_id: `{workflow_run_id}`",
        f"- project: `{project}`",
        f"- episode: `{episode}`",
        f"- workflow_key: `{workflow_key}`",
        f"- input_video: `{input_video}`",
        "",
        "## Workflow Status",
        "",
        f"- status: `{workflow_status}`",
        "",
        "## Step Status Table",
        "",
        "| step_key | step_type | status | child_run_id | reused | skipped |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for step in steps:
        lines.append(
            f"| {step.get('step_key', '')} | {step.get('step_type', '')} | {step.get('status', '')} | "
            f"{step.get('child_run_id', '')} | {step.get('reused', False)} | {step.get('skipped', False)} |"
        )

    lines.extend(["", "## Reused Steps", ""])
    if reused_steps:
        for step_key in reused_steps:
            lines.append(f"- `{step_key}`")
    else:
        lines.append("- none")

    lines.extend(["", "## Failed Steps", ""])
    if failed_steps:
        for step_key in failed_steps:
            lines.append(f"- `{step_key}`")
    else:
        lines.append("- none")

    lines.extend(["", "## Missing Outputs", ""])
    if missing_outputs:
        for item in missing_outputs:
            lines.append(f"- {item}")
    else:
        lines.append("- none")

    lines.extend(
        [
            "",
            "## Key Artifacts",
            "",
            _artifact_line("baseline preview", outputs.get("baseline_preview", "")),
            _artifact_line("player_v1 preview", outputs.get("player_v1_preview", "")),
            _artifact_line("vertical_stack_compare", outputs.get("vertical_stack_compare", "")),
            _artifact_line("compare_summary", outputs.get("compare_summary", "")),
            _artifact_line("selected_evidence_frames", outputs.get("selected_evidence_frames", "")),
            "",
            "## Output Registry",
            "",
        ]
    )
    for key, value in outputs.items():
        lines.append(f"- `{key}`: `{value}`")

    lines.extend(["", "## Next Action", "", f"- {next_action}"])
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
