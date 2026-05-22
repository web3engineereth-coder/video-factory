from __future__ import annotations

import math
import shutil
import subprocess
from pathlib import Path
from typing import Iterable

from PIL import Image, ImageDraw, ImageFont


ROOT = Path(__file__).resolve().parents[1]
ASSETS_DIR = ROOT / "assets"
FONTS_DIR = ASSETS_DIR / "fonts"
OUTPUT_DIR = ROOT / "output"
INPUT_DIR = ROOT / "input"
VIDEO_SIZE = (1080, 1920)


FONT_CANDIDATES = {
    "cn": [
        "SourceHanSansSC-Heavy.otf",
        "SourceHanSansCN-Heavy.otf",
        "SourceHanSansSC-Bold.otf",
        "SourceHanSansCN-Bold.otf",
        "SourceHanSansSC-Medium.otf",
        "SourceHanSansCN-Medium.otf",
        "SourceHanSansSC-Regular.otf",
        "SourceHanSansCN-Regular.otf",
    ],
    "cn_body": [
        "SourceHanSansSC-Regular.otf",
        "SourceHanSansCN-Regular.otf",
        "SourceHanSansSC-Normal.otf",
        "SourceHanSansSC-Medium.otf",
    ],
    "latin": [
        "NotoSans-Bold.ttf",
        "NotoSans-Regular.ttf",
        "SourceHanSans-Regular.otf",
        "SourceHanSansCN-Regular.otf",
        "SourceHanSansSC-Regular.otf",
    ],
    "mono": [
        "JetBrainsMono-Regular.ttf",
        "JetBrainsMono-Bold.ttf",
        "NotoSansMono-Regular.ttf",
        "NotoSansMono-Bold.ttf",
        "SourceHanSansSC-Regular.otf",
        "SourceHanSansSC-Normal.otf",
        "SourceHanSansSC-Medium.otf",
    ],
}


def project_path(path: Path | str) -> Path:
    path = Path(path)
    return path if path.is_absolute() else ROOT / path


def run(cmd: list[str], *, check: bool = True) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        cmd,
        check=check,
        cwd=ROOT,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )


def require_binary(name: str) -> None:
    if shutil.which(name) is None:
        raise SystemExit(f"Missing required command: {name}. Install it first, for example: brew install ffmpeg")


def ensure_dirs() -> None:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    FONTS_DIR.mkdir(parents=True, exist_ok=True)


def font_missing_message(kind: str, candidates: Iterable[str]) -> str:
    names = "\n".join(f"  - assets/fonts/{name}" for name in candidates)
    existing = sorted(path.name for path in FONTS_DIR.iterdir() if path.is_file()) if FONTS_DIR.exists() else []
    existing_names = "\n".join(f"  - assets/fonts/{name}" for name in existing) if existing else "  (none)"
    return (
        f"Missing font for: {kind}\n"
        "Candidate fonts:\n"
        f"{names}\n"
        "Existing files in assets/fonts/:\n"
        f"{existing_names}\n"
        "Do not rely on system fonts; this project loads fonts only from assets/fonts/."
    )


def find_font(kind: str) -> Path:
    ensure_dirs()
    candidates = FONT_CANDIDATES[kind]
    for name in candidates:
        path = FONTS_DIR / name
        if path.exists():
            return path
    for path in FONTS_DIR.iterdir():
        lower = path.name.lower()
        if kind in {"cn", "cn_body"} and ("sourcehansans" in lower or "notosanscjk" in lower or "notosanssc" in lower):
            return path
        if kind == "latin" and ("notosans" in lower or "sourcehansans" in lower):
            return path
        if kind == "mono" and ("jetbrainsmono" in lower or "notosansmono" in lower):
            return path
    raise SystemExit(font_missing_message(kind, candidates))


def load_font(kind: str, size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(str(find_font(kind)), size=size)


def font_family_for_ass(font_path: Path) -> str:
    stem = font_path.stem.lower()
    if "sourcehansans" in stem or "source-han-sans" in stem:
        return "Source Han Sans CN"
    if "notosanscjk" in stem:
        return "Noto Sans CJK SC"
    if "notosanssc" in stem or "noto-sans-sc" in stem:
        return "Noto Sans SC"
    if "notosans" in stem:
        return "Noto Sans"
    return font_path.stem


def vertical_gradient(size: tuple[int, int], top: tuple[int, int, int], bottom: tuple[int, int, int]) -> Image.Image:
    width, height = size
    image = Image.new("RGB", size)
    draw = ImageDraw.Draw(image)
    for y in range(height):
        ratio = y / max(1, height - 1)
        color = tuple(round(top[i] * (1 - ratio) + bottom[i] * ratio) for i in range(3))
        draw.line([(0, y), (width, y)], fill=color)
    return image


def text_size(draw: ImageDraw.ImageDraw, text: str, font: ImageFont.FreeTypeFont) -> tuple[int, int]:
    box = draw.textbbox((0, 0), text, font=font)
    return box[2] - box[0], box[3] - box[1]


def wrap_text(draw: ImageDraw.ImageDraw, text: str, font: ImageFont.FreeTypeFont, max_width: int) -> list[str]:
    text = " ".join(text.split())
    if not text:
        return []
    lines: list[str] = []
    current = ""
    for char in text:
        trial = current + char
        if text_size(draw, trial, font)[0] <= max_width or not current:
            current = trial
        else:
            lines.append(current.rstrip())
            current = char.lstrip()
    if current:
        lines.append(current.rstrip())
    return lines


def draw_multiline(
    draw: ImageDraw.ImageDraw,
    xy: tuple[int, int],
    lines: list[str],
    font: ImageFont.FreeTypeFont,
    fill: tuple[int, int, int],
    line_gap: int,
) -> int:
    x, y = xy
    for line in lines:
        draw.text((x, y), line, font=font, fill=fill)
        y += text_size(draw, line, font)[1] + line_gap
    return y


def save_png_as_video(image_path: Path, output_path: Path, duration: float) -> None:
    require_binary("ffmpeg")
    output_path.parent.mkdir(parents=True, exist_ok=True)
    result = run(
        [
            "ffmpeg",
            "-y",
            "-hide_banner",
            "-loop",
            "1",
            "-framerate",
            "30",
            "-t",
            f"{duration:.3f}",
            "-i",
            str(image_path),
            "-f",
            "lavfi",
            "-t",
            f"{duration:.3f}",
            "-i",
            "anullsrc=channel_layout=stereo:sample_rate=44100",
            "-vf",
            "scale=1080:1920,format=yuv420p",
            "-c:v",
            "h264_videotoolbox",
            "-b:v",
            "6M",
            "-c:a",
            "aac",
            "-shortest",
            "-movflags",
            "+faststart",
            str(output_path),
        ],
        check=False,
    )
    if result.returncode == 0:
        return
    fallback = run(
        [
            "ffmpeg",
            "-y",
            "-hide_banner",
            "-loop",
            "1",
            "-framerate",
            "30",
            "-t",
            f"{duration:.3f}",
            "-i",
            str(image_path),
            "-f",
            "lavfi",
            "-t",
            f"{duration:.3f}",
            "-i",
            "anullsrc=channel_layout=stereo:sample_rate=44100",
            "-vf",
            "scale=1080:1920,format=yuv420p",
            "-c:v",
            "libx264",
            "-preset",
            "medium",
            "-crf",
            "20",
            "-c:a",
            "aac",
            "-shortest",
            "-movflags",
            "+faststart",
            str(output_path),
        ],
        check=False,
    )
    if fallback.returncode != 0:
        raise SystemExit(fallback.stderr.strip() or result.stderr.strip() or "ffmpeg image-to-video failed")


def fit_font(kind: str, text: str, max_width: int, start_size: int, min_size: int) -> ImageFont.FreeTypeFont:
    probe = ImageDraw.Draw(Image.new("RGB", (10, 10)))
    for size in range(start_size, min_size - 1, -2):
        font = load_font(kind, size)
        if not wrap_text(probe, text, font, max_width):
            return font
        if max(text_size(probe, line, font)[0] for line in wrap_text(probe, text, font, max_width)) <= max_width:
            return font
    return load_font(kind, min_size)


def seconds_to_srt(seconds: float) -> str:
    total_ms = max(0, round(seconds * 1000))
    hours = math.floor(total_ms / 3_600_000)
    total_ms -= hours * 3_600_000
    minutes = math.floor(total_ms / 60_000)
    total_ms -= minutes * 60_000
    secs = math.floor(total_ms / 1000)
    millis = total_ms - secs * 1000
    return f"{hours:02d}:{minutes:02d}:{secs:02d},{millis:03d}"
