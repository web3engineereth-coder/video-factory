#!/usr/bin/env python
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path
from typing import Any

from common import OUTPUT_DIR, ROOT, project_path, require_binary, run


DEFAULT_CONFIG = ROOT / "content" / "episodes" / "episode01.json"


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Assemble publish video with optional opening, quote card, and endcard.")
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    parser.add_argument("--opening", type=Path, default=None)
    parser.add_argument("--main", type=Path, default=None)
    parser.add_argument("--quote", type=Path, default=None)
    parser.add_argument("--endcard", type=Path, default=None)
    parser.add_argument("--output", type=Path, default=None)
    return parser.parse_args()


def load_config(path: Path) -> dict[str, Any]:
    path = project_path(path)
    if not path.exists():
        raise SystemExit(f"Config file not found: {path}")
    return json.loads(path.read_text(encoding="utf-8"))


def episode_suffix(config: dict[str, Any]) -> str:
    return str(config.get("episode", "01")).zfill(2)


def default_paths(config: dict[str, Any]) -> dict[str, Path]:
    suffix = episode_suffix(config)
    endcard = config.get("endcard", {})
    outputs = config.get("outputs", {})
    return {
        "opening": project_path(outputs.get("opening", f"output/opening{suffix}.mp4")),
        "hooked": project_path(outputs.get("hooked", f"output/final{suffix}_hooked.mp4")),
        "captioned": project_path(outputs.get("captioned", f"output/final{suffix}_captioned.mp4")),
        "final": project_path(outputs.get("final", f"output/final{suffix}.mp4")),
        "quote": project_path(outputs.get("quote_card", f"output/quote_card{suffix}.mp4")),
        "endcard": project_path(endcard.get("output", outputs.get("endcard", f"output/endcard{suffix}.mp4"))),
        "publish": project_path(outputs.get("publish", f"output/final_publish{suffix}.mp4")),
    }


def quote_enabled(config: dict[str, Any]) -> bool:
    quote = config.get("quote_card")
    if isinstance(quote, dict):
        return bool(quote.get("enabled", True))
    return True


def endcard_enabled(config: dict[str, Any]) -> bool:
    workflow = config.get("workflow", {})
    if isinstance(workflow, dict) and "enable_endcard" in workflow:
        return bool(workflow.get("enable_endcard"))
    endcard = config.get("endcard")
    if isinstance(endcard, dict):
        return bool(endcard.get("enabled", True))
    return True


def step_enabled(config: dict[str, Any], step: str, default: bool = True) -> bool:
    return bool(config.get("steps", {}).get(step, default))


def ensure_endcard(config_path: Path, endcard_path: Path) -> None:
    if endcard_path.exists():
        return
    print(f"Endcard not found, generating: {endcard_path}")
    subprocess.run(
        [
            sys.executable,
            "scripts/generate_endcard.py",
            "--config",
            str(project_path(config_path)),
            "--output",
            str(endcard_path),
        ],
        cwd=ROOT,
        check=True,
    )


def resolve_segments(args: argparse.Namespace, config: dict[str, Any]) -> tuple[list[Path], Path]:
    paths = default_paths(config)
    segments: list[Path] = []
    workflow = config.get("workflow", {})
    skip_opening = bool(workflow.get("skip_opening", False)) if isinstance(workflow, dict) else False

    opening = project_path(args.opening) if args.opening else paths["opening"]
    if not skip_opening and step_enabled(config, "generate_opening", False) and opening.exists():
        segments.append(opening)
    elif not skip_opening and step_enabled(config, "generate_opening", False):
        print(f"Opening not found, skipping: {opening}")

    main_video = project_path(args.main) if args.main else (
        paths["captioned"] if paths["captioned"].exists()
        else paths["final"]
    )
    if not main_video.exists():
        raise SystemExit(f"Main video not found: {main_video}")
    segments.append(main_video)

    quote = project_path(args.quote) if args.quote else paths["quote"]
    if step_enabled(config, "generate_quote_card", False) and quote_enabled(config) and quote.exists():
        segments.append(quote)
    elif step_enabled(config, "generate_quote_card", False) and quote_enabled(config):
        print(f"Quote card not found, skipping: {quote}")

    endcard = project_path(args.endcard) if args.endcard else paths["endcard"]
    if endcard_enabled(config):
        ensure_endcard(args.config, endcard)
        if not endcard.exists():
            raise SystemExit(f"Endcard not found after generation: {endcard}")
        segments.append(endcard)

    output = project_path(args.output) if args.output else paths["publish"]
    return segments, output


def build_filter(segment_count: int) -> str:
    parts: list[str] = []
    concat_inputs: list[str] = []
    for index in range(segment_count):
        parts.append(
            f"[{index}:v]scale=1080:1920:force_original_aspect_ratio=increase,"
            f"crop=1080:1920,setsar=1,fps=30,format=yuv420p[v{index}]"
        )
        parts.append(
            f"[{index}:a]aformat=sample_fmts=fltp:sample_rates=44100:channel_layouts=stereo[a{index}]"
        )
        concat_inputs.append(f"[v{index}][a{index}]")
    parts.append("".join(concat_inputs) + f"concat=n={segment_count}:v=1:a=1[vout][aout]")
    return ";".join(parts)


def assemble(segments: list[Path], output: Path) -> None:
    require_binary("ffmpeg")
    if len(segments) < 2:
        raise SystemExit("Need at least main video plus one package segment to assemble.")
    output.parent.mkdir(parents=True, exist_ok=True)

    base = ["ffmpeg", "-y", "-hide_banner"]
    for segment in segments:
        base += ["-i", str(segment)]
    base += [
        "-filter_complex",
        build_filter(len(segments)),
        "-map",
        "[vout]",
        "-map",
        "[aout]",
        "-c:a",
        "aac",
        "-b:a",
        "192k",
        "-movflags",
        "+faststart",
    ]
    result = run(base + ["-c:v", "h264_videotoolbox", "-b:v", "8M", str(output)], check=False)
    if result.returncode == 0:
        return
    fallback = run(base + ["-c:v", "libx264", "-preset", "medium", "-crf", "20", str(output)], check=False)
    if fallback.returncode != 0:
        raise SystemExit(fallback.stderr.strip() or result.stderr.strip() or "ffmpeg assembly failed")


def main() -> None:
    args = parse_args()
    config = load_config(args.config)
    segments, output = resolve_segments(args, config)
    print("Assembling:")
    for segment in segments:
        print(f"- {segment}")
    assemble(segments, output)
    print(f"Wrote {output}")


if __name__ == "__main__":
    main()
