#!/usr/bin/env python
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
TEMPLATES_DIR = ROOT / "assets" / "templates"

TYPE_RULES = [
    ("yolo_game", r"YOLO|三角洲|游戏|外挂"),
    ("ai_tip", r"AI|ChatGPT|提示词|工具|周报"),
    ("web3_explain", r"Web3|钱包|助记词|链|授权"),
]


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Select a video template based on title and meta.")
    parser.add_argument("video_dir", type=Path, help="Path like videos/2026-05-18 ChatGPT Plus 免费了 先别激动.")
    return parser.parse_args()


def project_path(path: Path) -> Path:
    return path if path.is_absolute() else ROOT / path


def display_path(path: Path) -> str:
    try:
        return path.relative_to(ROOT).as_posix()
    except ValueError:
        return str(path)


def load_json(path: Path) -> dict:
    if not path.exists():
        raise SystemExit(f"Missing JSON file: {path}")
    return json.loads(path.read_text(encoding="utf-8"))


def save_json(path: Path, data: dict) -> None:
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def infer_type(title: str) -> str:
    for template_type, pattern in TYPE_RULES:
        if re.search(pattern, title, flags=re.IGNORECASE):
            return template_type
    return "default"


def template_path(template_name: str) -> Path:
    path = TEMPLATES_DIR / f"{template_name}.json"
    if path.exists():
        return path
    return TEMPLATES_DIR / "default.json"


def ensure_meta_defaults(meta: dict) -> dict:
    meta.setdefault("files", {})
    meta.setdefault("music", {})
    meta.setdefault("voice", {})
    meta.setdefault("editing", {})
    return meta


def main() -> None:
    args = parse_args()
    video_dir = project_path(args.video_dir)
    meta_path = video_dir / "meta.json"
    meta = ensure_meta_defaults(load_json(meta_path))

    title = str(meta.get("title") or "")
    inferred_type = infer_type(title)
    existing_template = str(meta.get("template") or "").strip()
    selected_template = existing_template if existing_template and existing_template != "default" else inferred_type
    if not (TEMPLATES_DIR / f"{selected_template}.json").exists():
        selected_template = inferred_type
    template = load_json(template_path(selected_template))

    meta["type"] = template.get("type", inferred_type)
    meta["template"] = template.get("type", inferred_type)

    music = meta["music"]
    music.setdefault("enabled", True)
    music["mood"] = template.get("music_mood", music.get("mood", "calm_explain"))
    music.setdefault("track_id", "")
    music.setdefault("path", "")
    music["volume"] = float(template.get("bgm_volume", music.get("volume", 0.08)))

    voice = meta["voice"]
    voice.setdefault("enabled", True)
    voice.setdefault("use_my_voice", True)
    voice.setdefault("provider", "gpt_sovits")
    voice["output"] = "voice.wav"
    voice["volume"] = float(template.get("voice_volume", voice.get("volume", 1.0)))

    editing = meta["editing"]
    editing["video_speed"] = float(template.get("video_speed", editing.get("video_speed", 1.0)))
    editing["cut_silence"] = bool(template.get("cut_silence", editing.get("cut_silence", False)))
    editing["voice_speed"] = float(template.get("voice_speed", editing.get("voice_speed", 1.0)))

    meta["subtitle_style"] = template.get("subtitle_style", meta.get("subtitle_style", {}))
    meta["output"] = template.get("output", meta.get("output", {"width": 1080, "height": 1920, "fps": 30}))
    if "intro_notice" in template:
        meta["intro_notice"] = template["intro_notice"]

    save_json(meta_path, meta)
    print(f"selected template: {meta['template']} -> {display_path(meta_path)}")


if __name__ == "__main__":
    main()
