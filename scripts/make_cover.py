#!/usr/bin/env python
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

from PIL import Image, ImageDraw, ImageEnhance, ImageFont


ROOT = Path(__file__).resolve().parents[1]
FONTS_DIR = ROOT / "assets" / "fonts"
SIZE = (1080, 1920)
SAFE_TOP = 300
SAFE_BOTTOM = 300
SAFE_SIDE = 60


FONT_CANDIDATES = [
    "SourceHanSansSC-Heavy.otf",
    "SourceHanSansSC-Bold.otf",
    "SourceHanSansSC-Medium.otf",
    "SourceHanSansSC-Regular.otf",
    "SourceHanSansCN-Heavy.otf",
    "SourceHanSansCN-Bold.otf",
    "NotoSansSC-Bold.otf",
    "NotoSansCJKsc-Bold.otf",
]


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Generate videos/date_slug/cover.png from cover_source.png.")
    parser.add_argument("video_dir", type=Path, help="Path like videos/2026-05-18 ChatGPT Plus 免费了 先别激动.")
    return parser.parse_args()


def project_path(path: Path) -> Path:
    return path if path.is_absolute() else ROOT / path


def display_path(path: Path) -> str:
    try:
        return path.relative_to(ROOT).as_posix()
    except ValueError:
        return str(path)


def load_meta(video_dir: Path) -> dict:
    meta_path = video_dir / "meta.json"
    if not meta_path.exists():
        raise SystemExit(f"Missing meta.json: {meta_path}")
    return json.loads(meta_path.read_text(encoding="utf-8"))


def section_text(markdown: str, heading: str) -> str:
    pattern = re.compile(rf"^#\s*{re.escape(heading)}\s*$", re.MULTILINE)
    match = pattern.search(markdown)
    if not match:
        return ""
    start = match.end()
    next_heading = re.search(r"^#\s+", markdown[start:], re.MULTILINE)
    end = start + next_heading.start() if next_heading else len(markdown)
    return markdown[start:end].strip()


def cover_text_from_script(video_dir: Path) -> tuple[str | None, str | None]:
    script_path = video_dir / "script.md"
    if not script_path.exists():
        return None, None
    section = section_text(script_path.read_text(encoding="utf-8"), "封面文案")
    if not section:
        return None, None
    title = None
    subtitle = None
    plain_lines: list[str] = []
    for raw_line in section.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        if line.startswith("主标题："):
            title = line.split("：", 1)[1].strip() or None
        elif line.startswith("副标题："):
            subtitle = line.split("：", 1)[1].strip() or None
        else:
            plain_lines.append(line)
    if title is None and plain_lines:
        title = plain_lines[0]
    if subtitle is None and len(plain_lines) > 1:
        subtitle = plain_lines[1]
    return title, subtitle


def choose_font() -> Path:
    for name in FONT_CANDIDATES:
        path = FONTS_DIR / name
        if path.exists():
            return path
    existing = sorted(path.name for path in FONTS_DIR.iterdir() if path.is_file()) if FONTS_DIR.exists() else []
    if existing:
        return FONTS_DIR / existing[0]
    candidates = "\n".join(f"  - assets/fonts/{name}" for name in FONT_CANDIDATES)
    raise SystemExit(f"Missing cover font. Put one of these files in assets/fonts/:\n{candidates}")


def fit_cover(image: Image.Image) -> Image.Image:
    image = image.convert("RGB")
    source_ratio = image.width / image.height
    target_ratio = SIZE[0] / SIZE[1]
    if source_ratio > target_ratio:
        new_height = SIZE[1]
        new_width = round(new_height * source_ratio)
    else:
        new_width = SIZE[0]
        new_height = round(new_width / source_ratio)
    resized = image.resize((new_width, new_height), Image.Resampling.LANCZOS)
    left = max(0, (new_width - SIZE[0]) // 2)
    top = max(0, (new_height - SIZE[1]) // 2)
    return resized.crop((left, top, left + SIZE[0], top + SIZE[1])).convert("RGBA")


def text_size(draw: ImageDraw.ImageDraw, text: str, font: ImageFont.FreeTypeFont) -> tuple[int, int]:
    box = draw.textbbox((0, 0), text, font=font, stroke_width=0)
    return box[2] - box[0], box[3] - box[1]


def wrap_text(draw: ImageDraw.ImageDraw, text: str, font: ImageFont.FreeTypeFont, max_width: int) -> list[str]:
    text = re.sub(r"\s+", "", text.strip())
    if not text:
        return []
    lines: list[str] = []
    current = ""
    for char in text:
        trial = current + char
        if not current or text_size(draw, trial, font)[0] <= max_width:
            current = trial
            continue
        lines.append(current.rstrip())
        current = char.lstrip()
    if current:
        lines.append(current.rstrip())
    return lines


def load_font_for_width(draw: ImageDraw.ImageDraw, text: str, font_path: Path, max_width: int) -> ImageFont.FreeTypeFont:
    for size in range(138, 72, -4):
        font = ImageFont.truetype(str(font_path), size=size)
        lines = wrap_text(draw, text, font, max_width)
        if len(lines) <= 2:
            return font
    return ImageFont.truetype(str(font_path), size=72)


def draw_left_text(
    draw: ImageDraw.ImageDraw,
    text: str,
    x: int,
    y: int,
    font: ImageFont.FreeTypeFont,
    fill: tuple[int, int, int],
    max_width: int,
    line_gap: int,
    stroke_scale: int = 20,
) -> int:
    lines = wrap_text(draw, text, font, max_width)
    for line in lines:
        _, height = text_size(draw, line, font)
        shadow_offset = max(5, font.size // 18)
        draw.text((x + shadow_offset, y + shadow_offset), line, font=font, fill=(0, 0, 0, 150))
        draw.text(
            (x, y),
            line,
            font=font,
            fill=fill,
            stroke_width=max(3, font.size // stroke_scale),
            stroke_fill=(0, 0, 0, 210),
        )
        y += height + line_gap
    return y


def add_readability_layer(canvas: Image.Image) -> None:
    overlay = Image.new("RGBA", SIZE, (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)
    for y in range(SAFE_TOP, SIZE[1]):
        ratio = (y - SAFE_TOP) / max(1, SIZE[1] - SAFE_TOP)
        alpha = int(4 + 120 * ratio)
        draw.line((0, y, SIZE[0], y), fill=(0, 0, 0, alpha))
    draw.rounded_rectangle(
        (40, 1180, SIZE[0] - 40, SIZE[1] - 120),
        radius=22,
        fill=(0, 0, 0, 72),
    )
    canvas.alpha_composite(overlay)


def draw_series_tag(draw: ImageDraw.ImageDraw, text: str, x: int, y: int, font_path: Path) -> int:
    font = ImageFont.truetype(str(font_path), size=34)
    padding_x = 18
    padding_y = 12
    width, height = text_size(draw, text, font)
    box = (x, y, x + width + padding_x * 2, y + height + padding_y * 2)
    draw.rounded_rectangle(box, radius=18, fill=(255, 214, 64, 255))
    draw.text((x + padding_x, y + padding_y - 2), text, font=font, fill=(18, 18, 18))
    return box[3]


def main() -> None:
    args = parse_args()
    video_dir = project_path(args.video_dir)
    meta = load_meta(video_dir)
    source_path = video_dir / "cover_source.png"
    if not source_path.exists():
        raise SystemExit(f"Missing cover source image: {source_path}")

    font_path = choose_font()
    source = Image.open(source_path)
    canvas = fit_cover(source)
    canvas = ImageEnhance.Sharpness(canvas).enhance(1.08)
    add_readability_layer(canvas)

    draw = ImageDraw.Draw(canvas)
    max_width = SIZE[0] - SAFE_SIDE * 2 - 40
    script_title, script_subtitle = cover_text_from_script(video_dir)
    title = str(script_title or meta.get("cover_title") or meta.get("title") or "").strip()
    subtitle = str(script_subtitle or meta.get("cover_subtitle") or "").strip()
    if not title:
        raise SystemExit("meta.json must contain cover_title or title.")

    title_font = load_font_for_width(draw, title, font_path, max_width)
    subtitle_font = ImageFont.truetype(str(font_path), size=max(44, min(62, title_font.size - 44)))
    left = SAFE_SIDE + 24
    y = 1210
    y = draw_series_tag(draw, "WEB3 经典错觉", left, y, font_path) + 30
    y = draw_left_text(draw, title, left, y, title_font, (255, 255, 255), max_width, 12, 16)
    if subtitle:
        y += 18
        draw_left_text(draw, subtitle, left, y, subtitle_font, (255, 220, 76), max_width, 10, 18)

    output_path = video_dir / "cover.png"
    canvas.convert("RGB").save(output_path, "PNG", optimize=True)
    print(f"created: {display_path(output_path)}")


if __name__ == "__main__":
    main()
