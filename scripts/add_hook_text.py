#!/usr/bin/env python
from __future__ import annotations

import argparse
import json
import subprocess
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw, ImageFont

from common import ROOT, find_font, project_path, require_binary, text_size


SIZE = (1080, 1920)
FPS = 30
DEFAULT_CONFIG = ROOT / "content" / "episodes" / "episode01.json"


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Overlay a short hook title on the first seconds of the captioned video.")
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    parser.add_argument("--input", type=Path, default=None)
    parser.add_argument("--output", type=Path, default=None)
    return parser.parse_args()


def load_config(path: Path) -> dict[str, Any]:
    path = project_path(path)
    if not path.exists():
        raise SystemExit(f"Config file not found: {path}")
    return json.loads(path.read_text(encoding="utf-8"))


def config_paths(config: dict[str, Any], input_arg: Path | None, output_arg: Path | None) -> tuple[Path, Path, str, float]:
    outputs = config.get("outputs", {})
    hook = config.get("hook", {})
    input_path = project_path(input_arg or outputs.get("captioned", "output/final01_captioned.mp4"))
    output_path = project_path(output_arg or hook.get("output", outputs.get("hooked", "output/final01_hooked.mp4")))
    text = str(hook.get("text", config.get("title", "Web3 = 虚拟币？")))
    duration = float(hook.get("duration", 2.0))
    return input_path, output_path, text, duration


def fit_font(text: str) -> ImageFont.FreeTypeFont:
    font_path = ROOT / "assets" / "fonts" / "SourceHanSansSC-Heavy.otf"
    if not font_path.exists():
        font_path = find_font("cn")
    probe = ImageDraw.Draw(Image.new("RGB", (10, 10)))
    for size in range(92, 60, -2):
        font = ImageFont.truetype(str(font_path), size=size)
        if text_size(probe, text, font)[0] <= 900:
            return font
    return ImageFont.truetype(str(font_path), size=60)


def draw_hook(image: Image.Image, text: str, timestamp: float, duration: float, font: ImageFont.FreeTypeFont) -> None:
    if timestamp > duration:
        return
    fade = min(1.0, timestamp / 0.35, max(0.0, (duration - timestamp) / 0.35))
    alpha = round(255 * fade)
    overlay = Image.new("RGBA", SIZE, (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)
    width, height = text_size(draw, text, font)
    y = 540 + round(18 * (1 - min(1.0, timestamp / 0.45)))
    draw.text(
        ((SIZE[0] - width) // 2, y),
        text,
        font=font,
        fill=(255, 255, 255, alpha),
        stroke_width=6,
        stroke_fill=(0, 0, 0, alpha),
    )
    image.paste(Image.alpha_composite(image.convert("RGBA"), overlay).convert("RGB"))


def add_hook(input_path: Path, output_path: Path, text: str, duration: float) -> None:
    require_binary("ffmpeg")
    require_binary("ffprobe")
    if not input_path.exists():
        raise SystemExit(f"Input video not found: {input_path}")
    output_path.parent.mkdir(parents=True, exist_ok=True)
    font = fit_font(text)
    frame_bytes = SIZE[0] * SIZE[1] * 3
    decoder = subprocess.Popen(
        [
            "ffmpeg",
            "-hide_banner",
            "-loglevel",
            "error",
            "-i",
            str(input_path),
            "-vf",
            "fps=30,scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,format=rgb24",
            "-f",
            "rawvideo",
            "pipe:1",
        ],
        stdout=subprocess.PIPE,
    )
    encoder = subprocess.Popen(
        [
            "ffmpeg",
            "-y",
            "-hide_banner",
            "-loglevel",
            "error",
            "-f",
            "rawvideo",
            "-pix_fmt",
            "rgb24",
            "-s",
            f"{SIZE[0]}x{SIZE[1]}",
            "-r",
            str(FPS),
            "-i",
            "pipe:0",
            "-i",
            str(input_path),
            "-map",
            "0:v",
            "-map",
            "1:a?",
            "-c:v",
            "h264_videotoolbox",
            "-b:v",
            "8M",
            "-c:a",
            "aac",
            "-b:a",
            "192k",
            "-shortest",
            "-pix_fmt",
            "yuv420p",
            "-movflags",
            "+faststart",
            str(output_path),
        ],
        stdin=subprocess.PIPE,
    )
    if decoder.stdout is None or encoder.stdin is None:
        raise SystemExit("Failed to open ffmpeg pipes.")
    frame_index = 0
    while True:
        raw = decoder.stdout.read(frame_bytes)
        if not raw or len(raw) != frame_bytes:
            break
        image = Image.frombytes("RGB", SIZE, raw)
        draw_hook(image, text, frame_index / FPS, duration, font)
        encoder.stdin.write(image.tobytes())
        frame_index += 1
    decoder.stdout.close()
    encoder.stdin.close()
    decoder_return = decoder.wait()
    encoder_return = encoder.wait()
    if decoder_return != 0 or encoder_return != 0:
        raise SystemExit(f"Hook overlay failed: decoder={decoder_return}, encoder={encoder_return}")


def main() -> None:
    args = parse_args()
    config = load_config(args.config)
    input_path, output_path, text, duration = config_paths(config, args.input, args.output)
    add_hook(input_path, output_path, text, duration)
    print(f"Wrote {output_path}")


if __name__ == "__main__":
    main()
