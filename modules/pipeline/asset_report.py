from __future__ import annotations

from pathlib import Path


def build_asset_promote_report(
    path: Path,
    *,
    promote_run_id: str,
    project: str,
    episode: str,
    source_workflow_run_id: str,
    inspect_summary: dict,
    copied_assets: list[dict],
    updated_assets: list[dict],
    success: bool,
    next_action: str,
) -> None:
    lines = [
        "# Asset Promote Report",
        "",
        f"- promote_run_id: `{promote_run_id}`",
        f"- project: `{project}`",
        f"- episode: `{episode}`",
        f"- source_workflow_run_id: `{source_workflow_run_id}`",
        "",
        "## Inspect Result",
        "",
        f"- workflow_status: `{inspect_summary.get('workflow_status', '')}`",
        f"- workflow_can_enter_next_stage: `{inspect_summary.get('workflow_can_enter_next_stage', False)}`",
        f"- vertical_stack_compare_exists: `{inspect_summary.get('vertical_stack_compare_exists', False)}`",
        f"- compare_summary_exists: `{inspect_summary.get('compare_summary_exists', False)}`",
        f"- selected_evidence_frames_exists: `{inspect_summary.get('selected_evidence_frames_exists', False)}`",
        "",
        "## Copied Assets",
        "",
    ]
    for item in copied_assets:
        lines.append(f"- `{item['key']}` -> `{item['path']}`")
    lines.extend(["", "## Updated Episode Assets", ""])
    for item in updated_assets:
        lines.append(f"- `{item['key']}` -> `{item['path']}`")
    lines.extend(["", "## Result", "", f"- success: `{'yes' if success else 'no'}`", f"- next_action: {next_action}"])
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
