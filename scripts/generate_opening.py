from __future__ import annotations

import argparse
import json
import math
import tempfile
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw

from common import OUTPUT_DIR, ROOT, VIDEO_SIZE, load_font, project_path, require_binary, run, text_size, vertical_gradient, wrap_text


DEFAULT_CONFIG = ROOT / "content" / "episodes" / "episode01.json"
DEFAULT_PLAN = OUTPUT_DIR / "content_plan.json"
DEFAULT_OUTPUT = OUTPUT_DIR / "opening01.mp4"
FPS = 30


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Generate opening title sequence.")
    parser.add_argument("--config", type=Path, default=None)
    parser.add_argument("--plan", type=Path, default=DEFAULT_PLAN)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--episode", default="01")
    return parser.parse_args()


def load_json(path: Path) -> dict[str, Any]:
    path = project_path(path)
    if not path.exists():
        raise SystemExit(f"JSON file not found: {path}")
    return json.loads(path.read_text(encoding="utf-8"))


def opening_settings(args: argparse.Namespace) -> tuple[list[str], float, str]:
    if args.config:
        config = load_json(args.config)
        opening = config.get("opening", {})
        screens = opening.get("screens") or [
            config.get("title", "Web3 经典错觉"),
            config.get("subtitle", ""),
            "这一期，先看规则，再看风险和机会",
        ]
        return [str(item) for item in screens if str(item).strip()], float(opening.get("duration", 2.7)), str(config.get("label", f"Web3 经典错觉 {args.episode}"))

    plan = load_json(args.plan)
    return [str(plan.get("title", "Web3 经典错觉")), str(plan.get("subtitle", ""))], 3.0, f"Web3 经典错觉 {args.episode}"


def ease(value: float) -> float:
    value = min(max(value, 0.0), 1.0)
    return value * value * (3 - 2 * value)


def render_frame(path: Path, text: str, label: str, progress: float) -> None:
    image = vertical_gradient(VIDEO_SIZE, (16, 24, 38), (43, 48, 58)).convert("RGBA")
    draw = ImageDraw.Draw(image)
    label_font = load_font("cn", 34)
    title_font = load_font("cn", 78)
    alpha = round(255 * ease(min(progress / 0.22, (1 - progress) / 0.18 if progress > 0.82 else 1)))
    lift = round(18 * (1 - ease(progress / 0.32)))

    draw.text((76, 160), label, font=label_font, fill=(203, 213, 225, min(alpha, 210)))
    lines = wrap_text(draw, text, title_font, 880)[:3]
    line_heights = [text_size(draw, line, title_font)[1] for line in lines]
    total_height = sum(line_heights) + max(0, len(lines) - 1) * 24
    y = (VIDEO_SIZE[1] - total_height) // 2 - 40 + lift
    for line, height in zip(lines, line_heights):
        width, _ = text_size(draw, line, title_font)
        draw.text(((VIDEO_SIZE[0] - width) // 2, y), line, font=title_font, fill=(248, 250, 252, alpha))
        y += height + 24
    image.convert("RGB").save(path)


def encode_frames(frame_dir: Path, output: Path, duration: float) -> None:
    require_binary("ffmpeg")
    output.parent.mkdir(parents=True, exist_ok=True)
    frame_pattern = frame_dir / "frame_%04d.png"
    base = [
        "ffmpeg",
        "-y",
        "-hide_banner",
        "-framerate",
        str(FPS),
        "-i",
        str(frame_pattern),
        "-f",
        "lavfi",
        "-t",
        f"{duration:.3f}",
        "-i",
        "anullsrc=channel_layout=stereo:sample_rate=44100",
        "-t",
        f"{duration:.3f}",
        "-c:a",
        "aac",
        "-shortest",
        "-pix_fmt",
        "yuv420p",
        "-movflags",
        "+faststart",
    ]
    result = run(base + ["-c:v", "h264_videotoolbox", "-b:v", "6M", str(output)], check=False)
    if result.returncode == 0:
        return
    fallback = run(base + ["-c:v", "libx264", "-preset", "medium", "-crf", "20", str(output)], check=False)
    if fallback.returncode != 0:
        raise SystemExit(fallback.stderr.strip() or result.stderr.strip() or "ffmpeg opening render failed")


def main() -> None:
    args = parse_args()
    screens, duration, label = opening_settings(args)
    total_frames = max(1, math.ceil(duration * FPS))
    with tempfile.TemporaryDirectory(prefix="opening_frames_") as temp:
        frame_dir = Path(temp)
        for index in range(total_frames):
            screen_index = min(len(screens) - 1, math.floor(index / total_frames * len(screens)))
            start = screen_index / len(screens)
            end = (screen_index + 1) / len(screens)
            progress = (index / total_frames - start) / max(0.001, end - start)
            render_frame(frame_dir / f"frame_{index + 1:04d}.png", screens[screen_index], label, progress)
        encode_frames(frame_dir, project_path(args.output), duration)
    print(f"Wrote {project_path(args.output)}")


if __name__ == "__main__":
    main()
