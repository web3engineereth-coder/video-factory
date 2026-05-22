from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from .path_resolver import get_project_root, load_simple_yaml


@dataclass(frozen=True)
class WorkflowBundle:
    episode_path: Path
    assets_path: Path
    workflow_path: Path
    workflow_config_path: Path
    episode: dict
    assets: dict
    workflow_ref: dict
    workflow_config: dict


def episode_dir(project: str, episode: str) -> Path:
    return get_project_root() / "projects" / project / "episodes" / episode


def load_workflow_bundle(project: str, episode: str) -> WorkflowBundle:
    base = episode_dir(project, episode)
    episode_path = base / "episode.yaml"
    assets_path = base / "assets.yaml"
    workflow_path = base / "workflow.yaml"
    if not episode_path.is_file():
        raise FileNotFoundError(f"episode config missing: {episode_path}")
    if not assets_path.is_file():
        raise FileNotFoundError(f"assets config missing: {assets_path}")
    if not workflow_path.is_file():
        raise FileNotFoundError(f"workflow config missing: {workflow_path}")

    episode_data = load_simple_yaml(episode_path)
    assets_data = load_simple_yaml(assets_path)
    workflow_ref = load_simple_yaml(workflow_path)
    workflow_config_ref = workflow_ref.get("config")
    if not isinstance(workflow_config_ref, str):
        raise ValueError(f"workflow.yaml must define string config path: {workflow_path}")
    workflow_config_path = get_project_root() / workflow_config_ref
    if not workflow_config_path.is_file():
        raise FileNotFoundError(f"workflow definition missing: {workflow_config_path}")
    workflow_config = load_simple_yaml(workflow_config_path)
    return WorkflowBundle(
        episode_path=episode_path,
        assets_path=assets_path,
        workflow_path=workflow_path,
        workflow_config_path=workflow_config_path,
        episode=episode_data,
        assets=assets_data,
        workflow_ref=workflow_ref,
        workflow_config=workflow_config,
    )
