from __future__ import annotations

from pathlib import Path
from typing import Any

from modules.pipeline.asset_registry import load_episode_assets


def _selected_map(project: str, episode: str) -> dict[str, Any]:
    payload = load_episode_assets(project, episode)
    selected = payload.get("selected_assets", [])
    if not isinstance(selected, list):
        return {}
    return {str(item.get("key", "")): item for item in selected if isinstance(item, dict) and item.get("key")}


def check_required_assets(project: str, episode: str, required: list[str]) -> tuple[dict[str, Any], int]:
    selected = _selected_map(project, episode)
    results: list[dict[str, Any]] = []
    all_pass = True

    for asset_key in required:
        asset = selected.get(asset_key)
        if not asset or not isinstance(asset, dict):
            results.append({"asset_key": asset_key, "status": "fail", "detail": f"missing asset: {asset_key}"})
            all_pass = False
            continue
        path_str = str(asset.get("path", ""))
        if not path_str:
            results.append({"asset_key": asset_key, "status": "fail", "detail": f"asset registered but path empty: {asset_key}"})
            all_pass = False
            continue
        if not Path(path_str).exists():
            results.append({"asset_key": asset_key, "status": "fail", "detail": f"asset registered but file missing: {path_str}"})
            all_pass = False
            continue
        results.append({"asset_key": asset_key, "status": "pass", "detail": path_str})

    payload: dict[str, Any] = {
        "project": project,
        "episode": episode,
        "required": required,
        "checks": results,
        "success": all_pass,
        "failure_reason": "; ".join(r["detail"] for r in results if r["status"] == "fail") if not all_pass else "",
    }
    return payload, 0 if all_pass else 1


def check_no_forbidden_files(paths: list[str], forbidden: list[str]) -> list[str]:
    violations: list[str] = []
    for path_str in paths:
        lower = Path(path_str).name.lower()
        for word in forbidden:
            if word.lower() in lower:
                violations.append(f"{path_str} contains forbidden keyword: {word}")
    return violations


def check_publish_outputs(reports_dir: Path, mode: str) -> dict[str, Any]:
    expected: dict[str, Path] = {
        "publish_report": reports_dir / "publish_report.md",
        "export_manifest": reports_dir / "export_manifest.json",
    }
    if mode == "export_final":
        export_key = "final_hardsub_mp4"
        expected[export_key] = reports_dir.parent / "artifacts" / "publish" / "final_hardsub.mp4"

    results: dict[str, Any] = {}
    all_present = True
    for key, path in expected.items():
        exists = path.is_file()
        results[key] = {"path": str(path), "exists": exists}
        if not exists:
            all_present = False
    return {"outputs": results, "all_present": all_present}
