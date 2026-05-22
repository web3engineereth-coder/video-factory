from __future__ import annotations

import copy
import json
import re
from pathlib import Path
from typing import Any

from common import ROOT, project_path


DEFAULTS_PATH = ROOT / "content" / "defaults.json"
EPISODES_DIR = ROOT / "content" / "episodes"
SCRIPTS_DIR = ROOT / "content" / "scripts"


def normalize_episode(value: str | int) -> str:
    text = str(value).strip()
    if not text:
        raise SystemExit("Episode is required.")
    if not text.isdigit():
        raise SystemExit(f"Episode must be numeric, got: {value}")
    return text.zfill(2)


def episode_config_path(episode: str | int) -> Path:
    return EPISODES_DIR / f"episode{normalize_episode(episode)}.json"


def episode_script_path(episode: str | int) -> Path:
    return SCRIPTS_DIR / f"episode{normalize_episode(episode)}.md"


def load_json(path: Path) -> dict[str, Any]:
    path = project_path(path)
    if not path.exists():
        raise SystemExit(f"JSON file not found: {path}")
    return json.loads(path.read_text(encoding="utf-8"))


def deep_merge(base: dict[str, Any], override: dict[str, Any]) -> dict[str, Any]:
    merged = copy.deepcopy(base)
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(merged.get(key), dict):
            merged[key] = deep_merge(merged[key], value)
        else:
            merged[key] = copy.deepcopy(value)
    return merged


def render_templates(value: Any, variables: dict[str, str]) -> Any:
    if isinstance(value, str):
        rendered = value
        for key, replacement in variables.items():
            rendered = rendered.replace("{" + key + "}", replacement)
        return rendered
    if isinstance(value, list):
        return [render_templates(item, variables) for item in value]
    if isinstance(value, dict):
        return {key: render_templates(item, variables) for key, item in value.items()}
    return value


def load_defaults() -> dict[str, Any]:
    return load_json(DEFAULTS_PATH)


def build_episode_config(
    episode: str,
    *,
    title: str,
    subtitle: str,
    overrides: dict[str, Any] | None = None,
) -> dict[str, Any]:
    episode = normalize_episode(episode)
    defaults = load_defaults()
    base = render_templates(defaults, {"episode": episode})
    config = deep_merge(
        base,
        {
            "episode": episode,
            "label": f"{base.get('series', 'Web3 经典错觉')} {episode}",
            "title": title,
            "subtitle": subtitle,
            "output": f"output/cover{episode}.png",
            "opening": {
                "screens": [
                    f"{base.get('series', 'Web3 经典错觉')} {episode}",
                    title,
                    subtitle,
                ]
            },
            "hook": {
                "text": title
            }
        },
    )
    if overrides:
        config = deep_merge(config, overrides)
    return config


def discover_episode_configs() -> list[Path]:
    if not EPISODES_DIR.exists():
        return []
    return sorted(EPISODES_DIR.glob("episode*.json"))


def episode_number_from_path(path: Path) -> str:
    match = re.search(r"episode(\d+)\.json$", path.name)
    if not match:
        raise SystemExit(f"Not an episode config path: {path}")
    return normalize_episode(match.group(1))
