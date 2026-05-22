from __future__ import annotations

import argparse
import json
import re
import subprocess
from dataclasses import dataclass
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from common import FONTS_DIR, OUTPUT_DIR, ROOT, find_font, project_path, require_binary, text_size


DEFAULT_INPUT = OUTPUT_DIR / "final01.mp4"
DEFAULT_SRT = OUTPUT_DIR / "final01.srt"
DEFAULT_OUTPUT = OUTPUT_DIR / "final01_captioned.mp4"
DEFAULT_CONFIG = ROOT / "content" / "episodes" / "episode01.json"
SIZE = (1080, 1920)
FPS = 30


@dataclass(frozen=True)
class Cue:
    start: float
    end: float
    text: str


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Burn styled Chinese subtitles into the final video.")
    parser.add_argument("--config", type=Path, default=None)
    parser.add_argument("--input", type=Path, default=DEFAULT_INPUT)
    parser.add_argument("--srt", type=Path, default=DEFAULT_SRT)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    return parser.parse_args()


def load_config(path: Path) -> dict:
    config_path = project_path(path)
    if not config_path.exists():
        raise SystemExit(f"Config file not found: {config_path}")
    return json.loads(config_path.read_text(encoding="utf-8"))


def config_paths(config: dict) -> tuple[Path, Path, Path, Path]:
    episode = str(config.get("episode", "01")).zfill(2)
    outputs = config.get("outputs", {})
    return (
        project_path(outputs.get("final", f"output/final{episode}.mp4")),
        project_path(outputs.get("final_srt", f"output/final{episode}.srt")),
        project_path(outputs.get("captioned", f"output/final{episode}_captioned.mp4")),
        project_path(outputs.get("preview_frame", f"work/episode{episode}/preview_frame.jpg")),
    )


def parse_timestamp(value: str) -> float:
    hours, minutes, rest = value.split(":")
    seconds, millis = rest.split(",")
    return int(hours) * 3600 + int(minutes) * 60 + int(seconds) + int(millis) / 1000


def parse_srt(path: Path) -> list[Cue]:
    text = path.read_text(encoding="utf-8").strip()
    if not text:
        return []
    cues: list[Cue] = []
    for block in re.split(r"\n\s*\n", text):
        lines = [line.strip() for line in block.splitlines() if line.strip()]
        if len(lines) < 3:
            continue
        time_line = lines[1]
        if "-->" not in time_line:
            continue
        start_text, end_text = [part.strip() for part in time_line.split("-->", 1)]
        cues.append(Cue(parse_timestamp(start_text), parse_timestamp(end_text), "\n".join(lines[2:])))
    return cues


def wrap_lines(draw: ImageDraw.ImageDraw, text: str, font: ImageFont.FreeTypeFont, max_width: int) -> list[str]:
    source_lines = []
    for line in text.splitlines():
        source_lines.extend(part for part in re.split(r"(?<=[，。！？；、,.!?;])", line) if part)
    lines: list[str] = []
    current = ""
    for part in source_lines:
        tokens = re.findall(r"[A-Za-z0-9][A-Za-z0-9.+#_-]*|\s+|.", part)
        for token in tokens:
            if token.isspace():
                token = " " if current else ""
            trial = current + token
            if not current or text_size(draw, trial, font)[0] <= max_width:
                current = trial
            else:
                lines.append(current.rstrip())
                current = token.lstrip()
                if current and text_size(draw, current, font)[0] > max_width:
                    overflow = current
                    current = ""
                    for char in overflow:
                        trial = current + char
                        if not current or text_size(draw, trial, font)[0] <= max_width:
                            current = trial
                        else:
                            lines.append(current.rstrip())
                            current = char
    if current:
        lines.append(current.rstrip())
    return lines[:2] if len(lines) > 2 else lines


def draw_subtitle(image: Image.Image, cue: Cue, font: ImageFont.FreeTypeFont) -> None:
    draw = ImageDraw.Draw(image)
    lines = wrap_lines(draw, cue.text, font, 900)
    if not lines:
        return
    line_gap = 12
    heights = [text_size(draw, line, font)[1] for line in lines]
    total_height = sum(heights) + line_gap * max(0, len(lines) - 1)
    y = SIZE[1] - 330 - total_height
    for line, height in zip(lines, heights):
        width, _ = text_size(draw, line, font)
        draw.text(
            ((SIZE[0] - width) // 2, y),
            line,
            font=font,
            fill=(255, 255, 255),
            stroke_width=5,
            stroke_fill=(0, 0, 0),
        )
        y += height + line_gap


def active_cue(cues: list[Cue], timestamp: float, start_index: int) -> tuple[Cue | None, int]:
    index = start_index
    while index < len(cues) and cues[index].end < timestamp:
        index += 1
    if index < len(cues) and cues[index].start <= timestamp <= cues[index].end:
        return cues[index], index
    return None, index


def burn(input_path: Path, srt_path: Path, output_path: Path) -> None:
    require_binary("ffmpeg")
    require_binary("ffprobe")
    if not input_path.exists():
        raise SystemExit(f"Input video not found: {input_path}")
    if not srt_path.exists():
        raise SystemExit(f"Subtitle file not found: {srt_path}")

    cues = parse_srt(srt_path)
    bold_font = FONTS_DIR / "SourceHanSansSC-Bold.otf"
    font_path = bold_font if bold_font.exists() else find_font("cn")
    font = ImageFont.truetype(str(font_path), size=56)
    output_path.parent.mkdir(parents=True, exist_ok=True)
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
    cue_index = 0
    while True:
        raw = decoder.stdout.read(frame_bytes)
        if not raw:
            break
        if len(raw) != frame_bytes:
            break
        image = Image.frombytes("RGB", SIZE, raw)
        cue, cue_index = active_cue(cues, frame_index / FPS, cue_index)
        if cue:
            draw_subtitle(image, cue, font)
        encoder.stdin.write(image.tobytes())
        frame_index += 1

    decoder.stdout.close()
    encoder.stdin.close()
    decoder_return = decoder.wait()
    encoder_return = encoder.wait()
    if decoder_return != 0 or encoder_return != 0:
        raise SystemExit(f"Subtitle burn failed: decoder={decoder_return}, encoder={encoder_return}")


def main() -> None:
    args = parse_args()
    preview_frame: Path | None = None
    if args.config:
        input_path, srt_path, output_path, preview_frame = config_paths(load_config(args.config))
    else:
        input_path, srt_path, output_path = project_path(args.input), project_path(args.srt), project_path(args.output)
    burn(input_path, srt_path, output_path)
    if preview_frame is not None:
        preview_frame.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(
            [
                "ffmpeg",
                "-y",
                "-hide_banner",
                "-loglevel",
                "error",
                "-ss",
                "3.0",
                "-i",
                str(output_path),
                "-frames:v",
                "1",
                str(preview_frame),
            ],
            check=True,
        )
        print(f"Preview frame: {preview_frame}")
    print(f"Wrote {output_path}")


if __name__ == "__main__":
    main()
