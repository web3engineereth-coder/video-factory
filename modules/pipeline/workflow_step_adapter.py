from __future__ import annotations

from abc import ABC, abstractmethod
from pathlib import Path
from typing import Any

from .path_resolver import get_project_root


class StepAdapter(ABC):
    @abstractmethod
    def step_type(self) -> str: ...

    @abstractmethod
    def expected_outputs(self, step: dict[str, Any]) -> list[str]: ...

    @abstractmethod
    def validate(self, step: dict[str, Any], context: dict[str, Any]) -> list[dict[str, Any]]:
        """
        Returns list of check dicts: {name, status ("pass"|"fail"), detail}
        context keys: project, episode, assets (raw assets.yaml dict), input_video
        """
        ...

    @abstractmethod
    def plan(
        self,
        step: dict[str, Any],
        context: dict[str, Any],
        resolved_run_ids: dict[str, str],
    ) -> dict[str, Any]:
        """
        Returns plan dict:
          action: "run_fresh" | "reuse" | "blocked"
          reuse_run_id: str
          reuse_note: str
          inputs: dict
        """
        ...


def _selected_map(assets: dict[str, Any]) -> dict[str, Any]:
    selected = assets.get("selected_assets", [])
    if not isinstance(selected, list):
        return {}
    return {
        str(item.get("key", "")): item
        for item in selected
        if isinstance(item, dict) and item.get("key")
    }


class SubtitleTaskAdapter(StepAdapter):
    def step_type(self) -> str:
        return "subtitle_task"

    def expected_outputs(self, step: dict[str, Any]) -> list[str]:
        return ["subtitles_srt", "subtitles_ass", "subtitle_manifest", "subtitle_check_report"]

    def validate(self, step: dict[str, Any], context: dict[str, Any]) -> list[dict[str, Any]]:
        checks: list[dict[str, Any]] = []
        step_key = str(step.get("step_key", "?"))
        assets = context.get("assets", {})
        selected = _selected_map(assets)

        required_assets = step.get("requires_assets", [])
        if not isinstance(required_assets, list):
            required_assets = []

        for asset_key in required_assets:
            asset = selected.get(str(asset_key))
            if not asset or not isinstance(asset, dict):
                checks.append({
                    "name": f"step.{step_key}.required_asset.{asset_key}",
                    "status": "fail",
                    "detail": f"missing asset: {asset_key}",
                })
                continue
            path_str = str(asset.get("path", ""))
            if not path_str:
                checks.append({
                    "name": f"step.{step_key}.required_asset.{asset_key}",
                    "status": "fail",
                    "detail": f"asset registered but path empty: {asset_key}",
                })
            elif not Path(path_str).exists():
                checks.append({
                    "name": f"step.{step_key}.required_asset.{asset_key}",
                    "status": "fail",
                    "detail": f"asset registered but file missing: {path_str}",
                })
            else:
                checks.append({
                    "name": f"step.{step_key}.required_asset.{asset_key}",
                    "status": "pass",
                    "detail": path_str,
                })

        config_path = get_project_root() / "configs" / "subtitle_pipeline.yaml"
        if not config_path.is_file():
            checks.append({
                "name": f"step.{step_key}.subtitle_config",
                "status": "fail",
                "detail": f"subtitle_pipeline.yaml missing: {config_path}",
            })
        else:
            checks.append({
                "name": f"step.{step_key}.subtitle_config",
                "status": "pass",
                "detail": str(config_path),
            })

        return checks

    def plan(
        self,
        step: dict[str, Any],
        context: dict[str, Any],
        resolved_run_ids: dict[str, str],
    ) -> dict[str, Any]:
        assets = context.get("assets", {})
        selected = _selected_map(assets)
        required_assets = step.get("requires_assets", [])
        if not isinstance(required_assets, list):
            required_assets = []

        missing = [
            str(k)
            for k in required_assets
            if not selected.get(str(k)) or not selected[str(k)].get("path")
        ]

        if missing:
            return {
                "action": "blocked",
                "reuse_run_id": "",
                "reuse_note": f"missing assets: {', '.join(missing)}",
                "inputs": {"requires_assets": required_assets},
            }

        return {
            "action": "run_fresh",
            "reuse_run_id": "",
            "reuse_note": "all required assets present",
            "inputs": {
                str(k): str(selected[str(k)].get("path", ""))
                for k in required_assets
                if str(k) in selected
            },
        }


class EditTaskAdapter(StepAdapter):
    def step_type(self) -> str:
        return "edit_task"

    def expected_outputs(self, step: dict[str, Any]) -> list[str]:
        mode = str(step.get("mode", "preview_no_tts"))
        if mode == "final_with_voice":
            return ["final_draft_mp4", "timeline_json", "edit_manifest", "edit_report"]
        return ["edit_preview_mp4", "timeline_json", "edit_manifest", "edit_report"]

    def validate(self, step: dict[str, Any], context: dict[str, Any]) -> list[dict[str, Any]]:
        checks: list[dict[str, Any]] = []
        step_key = str(step.get("step_key", "?"))
        assets = context.get("assets", {})
        selected = _selected_map(assets)

        required_assets = step.get("requires_assets", [])
        if not isinstance(required_assets, list):
            required_assets = []

        for asset_key in required_assets:
            asset = selected.get(str(asset_key))
            if not asset or not isinstance(asset, dict):
                checks.append({
                    "name": f"step.{step_key}.required_asset.{asset_key}",
                    "status": "fail",
                    "detail": f"missing asset: {asset_key}",
                })
                continue
            path_str = str(asset.get("path", ""))
            if not path_str:
                checks.append({
                    "name": f"step.{step_key}.required_asset.{asset_key}",
                    "status": "fail",
                    "detail": f"asset registered but path empty: {asset_key}",
                })
            elif not Path(path_str).exists():
                checks.append({
                    "name": f"step.{step_key}.required_asset.{asset_key}",
                    "status": "fail",
                    "detail": f"asset registered but file missing: {path_str}",
                })
            else:
                checks.append({
                    "name": f"step.{step_key}.required_asset.{asset_key}",
                    "status": "pass",
                    "detail": path_str,
                })

        config_path = get_project_root() / "configs" / "edit_pipeline.yaml"
        if not config_path.is_file():
            checks.append({
                "name": f"step.{step_key}.edit_config",
                "status": "fail",
                "detail": f"edit_pipeline.yaml missing: {config_path}",
            })
        else:
            checks.append({
                "name": f"step.{step_key}.edit_config",
                "status": "pass",
                "detail": str(config_path),
            })

        return checks

    def plan(
        self,
        step: dict[str, Any],
        context: dict[str, Any],
        resolved_run_ids: dict[str, str],
    ) -> dict[str, Any]:
        assets = context.get("assets", {})
        selected = _selected_map(assets)
        required_assets = step.get("requires_assets", [])
        if not isinstance(required_assets, list):
            required_assets = []

        missing = [
            str(k)
            for k in required_assets
            if not selected.get(str(k)) or not selected[str(k)].get("path")
        ]

        if missing:
            return {
                "action": "blocked",
                "reuse_run_id": "",
                "reuse_note": f"missing assets: {', '.join(missing)}",
                "inputs": {"requires_assets": required_assets, "mode": step.get("mode", "")},
            }

        return {
            "action": "run_fresh",
            "reuse_run_id": "",
            "reuse_note": f"all required assets present (mode={step.get('mode', '')})",
            "inputs": {
                str(k): str(selected[str(k)].get("path", ""))
                for k in required_assets
                if str(k) in selected
            },
        }


class PublishTaskAdapter(StepAdapter):
    def step_type(self) -> str:
        return "publish_task"

    def expected_outputs(self, step: dict[str, Any]) -> list[str]:
        mode = str(step.get("mode", "export_preview"))
        if mode == "export_final":
            return ["final_hardsub_mp4", "export_manifest", "publish_report"]
        return ["export_manifest", "publish_report"]

    def validate(self, step: dict[str, Any], context: dict[str, Any]) -> list[dict[str, Any]]:
        checks: list[dict[str, Any]] = []
        step_key = str(step.get("step_key", "?"))
        assets = context.get("assets", {})
        selected = _selected_map(assets)

        required_assets = step.get("requires_assets", [])
        if not isinstance(required_assets, list):
            required_assets = []

        for asset_key in required_assets:
            asset = selected.get(str(asset_key))
            if not asset or not isinstance(asset, dict):
                checks.append({
                    "name": f"step.{step_key}.required_asset.{asset_key}",
                    "status": "fail",
                    "detail": f"missing asset: {asset_key}",
                })
                continue
            path_str = str(asset.get("path", ""))
            if not path_str:
                checks.append({
                    "name": f"step.{step_key}.required_asset.{asset_key}",
                    "status": "fail",
                    "detail": f"asset registered but path empty: {asset_key}",
                })
            elif not Path(path_str).exists():
                checks.append({
                    "name": f"step.{step_key}.required_asset.{asset_key}",
                    "status": "fail",
                    "detail": f"asset registered but file missing: {path_str}",
                })
            else:
                checks.append({
                    "name": f"step.{step_key}.required_asset.{asset_key}",
                    "status": "pass",
                    "detail": path_str,
                })

        config_path = get_project_root() / "configs" / "publish_pipeline.yaml"
        if not config_path.is_file():
            checks.append({
                "name": f"step.{step_key}.publish_config",
                "status": "fail",
                "detail": f"publish_pipeline.yaml missing: {config_path}",
            })
        else:
            checks.append({
                "name": f"step.{step_key}.publish_config",
                "status": "pass",
                "detail": str(config_path),
            })

        return checks

    def plan(
        self,
        step: dict[str, Any],
        context: dict[str, Any],
        resolved_run_ids: dict[str, str],
    ) -> dict[str, Any]:
        assets = context.get("assets", {})
        selected = _selected_map(assets)
        required_assets = step.get("requires_assets", [])
        if not isinstance(required_assets, list):
            required_assets = []

        missing = [
            str(k)
            for k in required_assets
            if not selected.get(str(k)) or not selected[str(k)].get("path")
        ]

        if missing:
            return {
                "action": "blocked",
                "reuse_run_id": "",
                "reuse_note": f"missing assets: {', '.join(missing)}",
                "inputs": {"requires_assets": required_assets, "mode": step.get("mode", "")},
            }

        return {
            "action": "run_fresh",
            "reuse_run_id": "",
            "reuse_note": f"all required assets present (mode={step.get('mode', '')})",
            "inputs": {
                str(k): str(selected[str(k)].get("path", ""))
                for k in required_assets
                if str(k) in selected
            },
        }


_ADAPTERS: dict[str, StepAdapter] = {
    "subtitle_task": SubtitleTaskAdapter(),
    "edit_task": EditTaskAdapter(),
    "publish_task": PublishTaskAdapter(),
}


def get_adapter(step_type: str) -> StepAdapter | None:
    return _ADAPTERS.get(step_type)
