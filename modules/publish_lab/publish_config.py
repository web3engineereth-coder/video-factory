from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from modules.pipeline.path_resolver import get_project_root, load_simple_yaml


@dataclass(frozen=True)
class PublishConfig:
    modes: list[str]
    export_path_preview: str
    export_path_final: str
    preview_required_assets: list[str]
    final_required_assets: list[str]
    forbidden_keywords: list[str]


def _config_path() -> Path:
    return get_project_root() / "configs" / "publish_pipeline.yaml"


def load_publish_config() -> PublishConfig:
    raw = load_simple_yaml(_config_path())
    modes_raw = raw.get("modes", ["export_preview", "export_final"])
    modes = [str(m) for m in modes_raw] if isinstance(modes_raw, list) else ["export_preview", "export_final"]

    export_paths = raw.get("export_paths") if isinstance(raw.get("export_paths"), dict) else {}
    requirements = raw.get("requirements") if isinstance(raw.get("requirements"), dict) else {}
    preview_req = requirements.get("preview") if isinstance(requirements.get("preview"), dict) else {}
    final_req = requirements.get("final") if isinstance(requirements.get("final"), dict) else {}

    return PublishConfig(
        modes=modes,
        export_path_preview=str(export_paths.get("preview", "storage/exports/{project}/{episode}/final_compare_preview.mp4")),
        export_path_final=str(export_paths.get("final", "storage/exports/{project}/{episode}/final_hardsub.mp4")),
        preview_required_assets=[str(a) for a in preview_req.get("required_assets", ["yolo_compare_video"])],
        final_required_assets=[str(a) for a in final_req.get("required_assets", ["final_draft_video", "publish_note"])],
        forbidden_keywords=[str(w) for w in raw.get("forbidden_keywords", [])],
    )
