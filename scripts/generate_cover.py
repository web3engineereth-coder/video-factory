#!/usr/bin/env python
from __future__ import annotations

import argparse
import json
import shutil
import subprocess
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont


ROOT = Path(__file__).resolve().parents[1]
FONTS_DIR = ROOT / "assets" / "fonts"
DEFAULT_CONFIG = ROOT / "content" / "episodes" / "episode01.json"
DEFAULT_REPORT = ROOT / "work" / "episode01" / "cover_check_report.md"

FONT_CANDIDATES = {
    "Chinese title": [
        "SourceHanSansSC-Heavy.otf",
        "SourceHanSansCN-Heavy.otf",
        "SourceHanSansSC-Bold.otf",
        "SourceHanSansCN-Bold.otf",
        "SourceHanSansSC-Medium.otf",
        "SourceHanSansCN-Medium.otf",
        "SourceHanSansSC-Regular.otf",
        "SourceHanSansCN-Regular.otf",
    ],
    "Chinese label": [
        "SourceHanSansSC-Medium.otf",
        "SourceHanSansCN-Medium.otf",
        "SourceHanSansSC-Bold.otf",
        "SourceHanSansCN-Bold.otf",
        "SourceHanSansSC-Regular.otf",
        "SourceHanSansCN-Regular.otf",
    ],
    "Chinese body": [
        "SourceHanSansSC-Regular.otf",
        "SourceHanSansCN-Regular.otf",
        "SourceHanSansSC-Normal.otf",
        "SourceHanSansSC-Medium.otf",
    ],
    "Latin": [
        "NotoSans-Regular.ttf",
        "SourceHanSansSC-Regular.otf",
        "SourceHanSansCN-Regular.otf",
    ],
    "Mono": [
        "JetBrainsMono-Regular.ttf",
        "SourceHanSansSC-Regular.otf",
        "SourceHanSansCN-Regular.otf",
    ],
}


def project_path(path: str | Path) -> Path:
    path = Path(path)
    return path if path.is_absolute() else ROOT / path


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Generate a config-driven short video cover.")
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    parser.add_argument("--title", default=None)
    parser.add_argument("--subtitle", default=None)
    parser.add_argument("--output", type=Path, default=None)
    return parser.parse_args()


def load_config(path: Path) -> dict[str, Any]:
    path = project_path(path)
    if not path.exists():
        raise SystemExit(f"Config file not found: {path}")
    with path.open("r", encoding="utf-8") as file:
        return json.load(file)


def require_binary(name: str) -> None:
    if shutil.which(name) is None:
        raise SystemExit(f"Missing required command: {name}. Install it first, for example: brew install ffmpeg")


def run_ffmpeg(cmd: list[str]) -> None:
    result = subprocess.run(cmd, cwd=ROOT, text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=False)
    if result.returncode != 0:
        raise SystemExit(result.stderr.strip() or "ffmpeg command failed")


def font_error(usage: str, candidates: list[str]) -> str:
    candidate_lines = "\n".join(f"  - assets/fonts/{name}" for name in candidates)
    existing = sorted(path.name for path in FONTS_DIR.iterdir() if path.is_file()) if FONTS_DIR.exists() else []
    existing_lines = "\n".join(f"  - assets/fonts/{name}" for name in existing) if existing else "  (none)"
    return (
        f"Missing font for: {usage}\n"
        "Candidate fonts:\n"
        f"{candidate_lines}\n"
        "Existing files in assets/fonts/:\n"
        f"{existing_lines}\n"
        "This project does not use random system fonts."
    )


def choose_font(usage: str) -> Path:
    candidates = FONT_CANDIDATES[usage]
    for filename in candidates:
        path = FONTS_DIR / filename
        if path.exists():
            return path
    raise SystemExit(font_error(usage, candidates))


def load_candidate_font(usage: str, size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(str(choose_font(usage)), size=size)


def load_font_with_path(usage: str, size: int) -> tuple[ImageFont.FreeTypeFont, Path]:
    path = choose_font(usage)
    return ImageFont.truetype(str(path), size=size), path


def load_fonts() -> tuple[dict[str, ImageFont.FreeTypeFont], dict[str, Path]]:
    label, label_path = load_font_with_path("Chinese label", 32)
    title, title_path = load_font_with_path("Chinese title", 126)
    subtitle, subtitle_path = load_font_with_path("Chinese body", 42)
    author, author_path = load_font_with_path("Chinese body", 32)
    latin, latin_path = load_font_with_path("Latin", 30)
    mono, mono_path = load_font_with_path("Mono", 24)
    return (
        {
            "label": label,
            "title": title,
            "subtitle": subtitle,
            "author": author,
            "latin": latin,
            "mono": mono,
        },
        {
            "label": label_path,
            "title": title_path,
            "subtitle": subtitle_path,
            "author": author_path,
            "latin": latin_path,
            "mono": mono_path,
        },
    )


def load_video_cover_fonts() -> tuple[dict[str, ImageFont.FreeTypeFont], dict[str, Path]]:
    label, label_path = load_font_with_path("Chinese label", 34)
    title, title_path = load_font_with_path("Chinese title", 100)
    subtitle, subtitle_path = load_font_with_path("Chinese body", 38)
    author, author_path = load_font_with_path("Chinese body", 32)
    return (
        {
            "label": label,
            "title": title,
            "subtitle": subtitle,
            "author": author,
        },
        {
            "label": label_path,
            "title": title_path,
            "subtitle": subtitle_path,
            "author": author_path,
        },
    )


def hex_to_rgb(value: str) -> tuple[int, int, int]:
    value = value.strip().lstrip("#")
    if len(value) != 6:
        raise SystemExit(f"Invalid hex color: #{value}")
    return tuple(int(value[index : index + 2], 16) for index in (0, 2, 4))


def vertical_gradient(
    size: tuple[int, int],
    top: tuple[int, int, int],
    bottom: tuple[int, int, int],
) -> Image.Image:
    width, height = size
    image = Image.new("RGB", size)
    draw = ImageDraw.Draw(image)
    for y in range(height):
        ratio = y / max(1, height - 1)
        color = tuple(round(top[i] * (1 - ratio) + bottom[i] * ratio) for i in range(3))
        draw.line((0, y, width, y), fill=color)
    return image.convert("RGBA")


def three_stop_gradient(
    size: tuple[int, int],
    top: tuple[int, int, int],
    middle: tuple[int, int, int],
    bottom: tuple[int, int, int],
) -> Image.Image:
    width, height = size
    image = Image.new("RGB", size)
    draw = ImageDraw.Draw(image)
    midpoint = 0.48
    for y in range(height):
        ratio = y / max(1, height - 1)
        if ratio <= midpoint:
            local = ratio / midpoint
            color = tuple(round(top[i] * (1 - local) + middle[i] * local) for i in range(3))
        else:
            local = (ratio - midpoint) / (1 - midpoint)
            color = tuple(round(middle[i] * (1 - local) + bottom[i] * local) for i in range(3))
        draw.line((0, y, width, y), fill=color)
    return image.convert("RGBA")


def add_radial_light(
    canvas: Image.Image,
    center: tuple[int, int],
    radius: int,
    color: tuple[int, int, int],
    strength: int,
) -> None:
    width, height = canvas.size
    glow = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    pixels = glow.load()
    cx, cy = center
    for y in range(max(0, cy - radius), min(height, cy + radius)):
        for x in range(max(0, cx - radius), min(width, cx + radius)):
            distance = ((x - cx) ** 2 + (y - cy) ** 2) ** 0.5
            if distance > radius:
                continue
            ratio = 1 - distance / radius
            alpha = round(strength * (ratio**2))
            pixels[x, y] = (*color, alpha)
    canvas.alpha_composite(glow.filter(ImageFilter.GaussianBlur(16)))


def add_vignette(canvas: Image.Image, strength: int = 90) -> None:
    width, height = canvas.size
    vignette = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    pixels = vignette.load()
    cx, cy = width / 2, height / 2
    max_distance = (cx**2 + cy**2) ** 0.5
    for y in range(height):
        for x in range(width):
            distance = ((x - cx) ** 2 + (y - cy) ** 2) ** 0.5
            ratio = max(0.0, (distance / max_distance - 0.42) / 0.58)
            alpha = round(strength * (ratio**1.7))
            if alpha:
                pixels[x, y] = (0, 0, 0, alpha)
    canvas.alpha_composite(vignette)


def fit_image_to_cover(image: Image.Image, size: tuple[int, int]) -> Image.Image:
    width, height = size
    source = image.convert("RGB")
    scale = max(width / source.width, height / source.height)
    resized = source.resize((round(source.width * scale), round(source.height * scale)), Image.Resampling.LANCZOS)
    left = max(0, (resized.width - width) // 2)
    top = max(0, (resized.height - height) // 2)
    return resized.crop((left, top, left + width, top + height)).convert("RGBA")


def add_cover_scrim(canvas: Image.Image) -> None:
    width, height = canvas.size
    canvas.alpha_composite(Image.new("RGBA", canvas.size, (3, 10, 20, 28)))

    overlay = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
    pixels = overlay.load()
    for y in range(height):
        bottom_ratio = max(0.0, (y - height * 0.42) / (height * 0.58))
        top_ratio = max(0.0, (height * 0.22 - y) / (height * 0.22))
        alpha = round(158 * (bottom_ratio**1.35) + 48 * (top_ratio**1.8))
        if alpha:
            for x in range(width):
                pixels[x, y] = (0, 0, 0, min(210, alpha))
    canvas.alpha_composite(overlay)

    side = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
    side_pixels = side.load()
    for x in range(width):
        ratio = max(0.0, 1 - x / (width * 0.72))
        alpha = round(62 * (ratio**1.4))
        if alpha:
            for y in range(height):
                side_pixels[x, y] = (4, 10, 22, alpha)
    canvas.alpha_composite(side)


def extract_first_frame(config: dict[str, Any], size: tuple[int, int]) -> tuple[Image.Image, Path]:
    require_binary("ffmpeg")
    episode = str(config.get("episode", "01")).zfill(2)
    cover_config = config.get("cover", {}) if isinstance(config.get("cover"), dict) else {}
    input_path = project_path(config.get("input", f"input/raw{episode}.mp4"))
    if not input_path.exists():
        raise SystemExit(f"Input video not found for cover first frame: {input_path}")
    frame_time = float(cover_config.get("frame_time", 0))
    frame_path = project_path(cover_config.get("frame_output", f"work/episode{episode}/cover_first_frame.png"))
    frame_path.parent.mkdir(parents=True, exist_ok=True)
    run_ffmpeg(
        [
            "ffmpeg",
            "-y",
            "-hide_banner",
            "-ss",
            f"{frame_time:.3f}",
            "-i",
            str(input_path),
            "-frames:v",
            "1",
            "-update",
            "1",
            str(frame_path),
        ]
    )
    frame = Image.open(frame_path)
    cover = fit_image_to_cover(frame, size)
    cover = ImageEnhance.Contrast(cover).enhance(1.05)
    cover = ImageEnhance.Color(cover).enhance(0.92)
    return cover, frame_path


def text_size(draw: ImageDraw.ImageDraw, text: str, font: ImageFont.FreeTypeFont) -> tuple[int, int]:
    box = draw.textbbox((0, 0), text, font=font)
    return box[2] - box[0], box[3] - box[1]


def wrap_text(draw: ImageDraw.ImageDraw, text: str, font: ImageFont.FreeTypeFont, max_width: int) -> list[str]:
    text = " ".join(str(text).split())
    lines: list[str] = []
    current = ""
    for char in text:
        trial = current + char
        if not current or text_size(draw, trial, font)[0] <= max_width:
            current = trial
        else:
            lines.append(current)
            current = char
    if current:
        lines.append(current)
    return lines


def fit_title_font(text: str, max_width: int, max_lines: int) -> ImageFont.FreeTypeFont:
    probe = ImageDraw.Draw(Image.new("RGB", (10, 10)))
    for size in range(96, 81, -2):
        font = load_candidate_font("Chinese title", size)
        lines = wrap_text(probe, text, font, max_width)
        if len(lines) <= max_lines:
            return font
    return load_candidate_font("Chinese title", 82)


def cut_white_background(path: Path) -> Image.Image:
    source = Image.open(path).convert("RGBA")
    rgb = source.convert("RGB")
    mask_data: list[int] = []
    pixel_data = rgb.get_flattened_data() if hasattr(rgb, "get_flattened_data") else rgb.getdata()
    for r, g, b in pixel_data:
        low = min(r, g, b)
        high = max(r, g, b)
        spread = high - low
        if low >= 248 and spread <= 9:
            alpha = 0
        elif low >= 238 and spread <= 18:
            alpha = round((248 - low) / 10 * 255)
        else:
            alpha = 255
        mask_data.append(max(0, min(255, alpha)))
    mask = Image.new("L", source.size)
    mask.putdata(mask_data)
    bbox = mask.getbbox()
    if bbox is None:
        raise SystemExit(f"Could not find portrait subject in avatar: {path}")

    left, top, right, bottom = bbox
    pad = 18
    crop_box = (
        max(0, left - pad),
        max(0, top - pad),
        min(source.width, right + pad),
        min(source.height, bottom + pad),
    )
    cropped = source.crop(crop_box)
    cropped_mask = mask.crop(crop_box).filter(ImageFilter.MinFilter(3)).filter(ImageFilter.GaussianBlur(0.85))
    cropped.putalpha(cropped_mask)
    return cropped


def resize_portrait_by_height(portrait: Image.Image, target_height: int) -> Image.Image:
    ratio = target_height / portrait.height
    target_width = round(portrait.width * ratio)
    return portrait.resize((target_width, target_height), Image.Resampling.LANCZOS)


def place_portrait(canvas: Image.Image, avatar_path: Path) -> None:
    if not avatar_path.exists():
        raise SystemExit(f"Avatar image not found: {avatar_path}")

    width, height = canvas.size
    target_height = round(height * 0.72)
    portrait = resize_portrait_by_height(cut_white_background(avatar_path), target_height)
    x = width - portrait.width + 360
    y = 460
    y = max(150, y)

    alpha = portrait.getchannel("A")
    shadow_alpha = alpha.filter(ImageFilter.GaussianBlur(32)).point(lambda value: min(68, round(value * 0.24)))
    ImageDraw.Draw(shadow_alpha).rectangle((0, portrait.height - 90, portrait.width, portrait.height), fill=0)
    shadow = Image.new("RGBA", portrait.size, (0, 0, 0, 0))
    shadow.putalpha(shadow_alpha)
    canvas.alpha_composite(shadow, (x + 18, y + 24))
    canvas.alpha_composite(portrait, (x, y))

    bottom_fade = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    fade_pixels = bottom_fade.load()
    for fade_y in range(height - 240, height):
        ratio = (fade_y - (height - 240)) / 240
        alpha_value = round(42 * ratio)
        for fade_x in range(width):
            fade_pixels[fade_x, fade_y] = (0, 0, 0, alpha_value)
    canvas.alpha_composite(bottom_fade)


def draw_label(
    draw: ImageDraw.ImageDraw,
    label: str,
    xy: tuple[int, int],
    font: ImageFont.FreeTypeFont,
    text_color: tuple[int, int, int],
    border_color: tuple[int, int, int],
) -> None:
    x, y = xy
    padding_x = 18
    padding_y = 10
    label_width, label_height = text_size(draw, label, font)
    box = (x, y, x + label_width + padding_x * 2, y + label_height + padding_y * 2)
    draw.rounded_rectangle(box, radius=7, outline=(*border_color, 72), width=2, fill=(8, 16, 31, 88))
    draw.text((x + padding_x, y + padding_y - 2), label, font=font, fill=(*text_color, 198))


def split_video_cover_title(title: str) -> tuple[str, list[str]]:
    title = str(title).strip()
    if "：" in title:
        prefix, main = title.split("：", 1)
        label = f"{prefix}："
    elif ":" in title:
        prefix, main = title.split(":", 1)
        label = f"{prefix}:"
    else:
        label, main = "", title
    main = main.strip()
    if "，" in main:
        parts = [part for part in main.split("，") if part]
        lines = [parts[0] + "，"] + parts[1:]
    else:
        probe = ImageDraw.Draw(Image.new("RGB", (10, 10)))
        lines = wrap_text(probe, main, load_candidate_font("Chinese title", 100), 760)
    return label, lines[:3]


def draw_video_first_frame_text(
    image: Image.Image,
    config: dict[str, Any],
    fonts: dict[str, ImageFont.FreeTypeFont],
) -> None:
    draw = ImageDraw.Draw(image)
    cover_config = config.get("cover", {}) if isinstance(config.get("cover"), dict) else {}
    title = str(cover_config.get("title") or config.get("title", ""))
    subtitle = str(cover_config.get("subtitle") or config.get("subtitle", ""))
    author = str(config.get("author", ""))
    label, title_lines = split_video_cover_title(title)

    safe_x = 64
    label_text = label or str(config.get("label", ""))
    if label_text:
        label_width, label_height = text_size(draw, label_text, fonts["label"])
        box = (safe_x, 92, safe_x + label_width + 34, 92 + label_height + 22)
        draw.rounded_rectangle(box, radius=8, outline=(229, 231, 235, 110), width=2, fill=(3, 9, 20, 120))
        draw.text((safe_x + 17, 100), label_text, font=fonts["label"], fill=(231, 235, 241, 220))

    y = 1040
    for line in title_lines:
        draw.text(
            (safe_x, y),
            line,
            font=fonts["title"],
            fill=(248, 250, 252),
            stroke_width=5,
            stroke_fill=(0, 0, 0, 150),
        )
        y += text_size(draw, line, fonts["title"])[1] + 22

    y += 20
    for line in wrap_text(draw, subtitle, fonts["subtitle"], 820)[:2]:
        draw.text(
            (safe_x, y),
            line,
            font=fonts["subtitle"],
            fill=(221, 226, 234),
            stroke_width=3,
            stroke_fill=(0, 0, 0, 118),
        )
        y += text_size(draw, line, fonts["subtitle"])[1] + 14

    line_y = 1650
    draw.line((safe_x, line_y, safe_x + 190, line_y), fill=(229, 231, 235, 150), width=2)
    draw.text(
        (safe_x, 1690),
        author,
        font=fonts["author"],
        fill=(214, 220, 230),
        stroke_width=2,
        stroke_fill=(0, 0, 0, 95),
    )


def draw_text_block(
    image: Image.Image,
    config: dict[str, Any],
    fonts: dict[str, ImageFont.FreeTypeFont],
    colors: dict[str, tuple[int, int, int]],
) -> None:
    draw = ImageDraw.Draw(image)
    safe_x = 70
    safe_width = 580
    draw_label(draw, config["label"], (safe_x, 120), fonts["label"], colors["primary_text"], colors["accent"])

    title = str(config["title"])
    title_font = fonts["title"] if text_size(draw, "虚拟币？", fonts["title"])[0] <= safe_width else fit_title_font(title, safe_width, 3)
    if title == "Web3 = 虚拟币？":
        title_lines = ["Web3 =", "虚拟币？"]
    else:
        title_lines = wrap_text(draw, title, title_font, safe_width)[:3]
    y = 430
    for line in title_lines:
        draw.text((safe_x + 4, y + 5), line, font=title_font, fill=(0, 0, 0, 92))
        draw.text((safe_x, y), line, font=title_font, fill=colors["primary_text"])
        y += text_size(draw, line, title_font)[1] + 28

    y += 44
    subtitle_lines = wrap_text(draw, config["subtitle"], fonts["subtitle"], safe_width)[:3]
    for line in subtitle_lines:
        draw.text((safe_x + 3, y + 3), line, font=fonts["subtitle"], fill=(0, 0, 0, 72))
        draw.text((safe_x, y), line, font=fonts["subtitle"], fill=(174, 184, 198))
        y += text_size(draw, line, fonts["subtitle"])[1] + 16

    line_y = 1618
    draw.line((safe_x, line_y, safe_x + 190, line_y), fill=(209, 213, 219, 145), width=2)
    draw.text((safe_x, 1658), config["author"], font=fonts["author"], fill=(190, 199, 211))


def render_cover(config: dict[str, Any]) -> Path:
    size_config = config.get("size", {})
    width = int(size_config.get("width", 1080))
    height = int(size_config.get("height", 1920))
    theme = config.get("theme", {})
    colors = {
        "background_top": hex_to_rgb(theme.get("background_top", "#0B1220")),
        "background_middle": hex_to_rgb(theme.get("background_middle", "#172033")),
        "background_bottom": hex_to_rgb(theme.get("background_bottom", "#252B34")),
        "primary_text": hex_to_rgb(theme.get("primary_text", "#F8FAFC")),
        "secondary_text": hex_to_rgb(theme.get("secondary_text", "#D1D5DB")),
        "muted_text": hex_to_rgb(theme.get("muted_text", "#9CA3AF")),
        "accent": hex_to_rgb(theme.get("accent", "#FFFFFF")),
    }

    cover_config = config.get("cover", {}) if isinstance(config.get("cover"), dict) else {}
    cover_source = str(cover_config.get("source", "avatar"))
    required_keys = ["episode", "label", "title", "subtitle", "author", "output"]
    if cover_source != "video_first_frame":
        required_keys.append("avatar")
    for key in required_keys:
        if not config.get(key):
            raise SystemExit(f"Missing required config field: {key}")

    if cover_source == "video_first_frame":
        fonts, font_paths = load_video_cover_fonts()
        canvas, frame_path = extract_first_frame(config, (width, height))
        add_cover_scrim(canvas)
        add_vignette(canvas, 72)
        draw_video_first_frame_text(canvas, config, fonts)
        config["_cover_source_path"] = frame_path
    else:
        fonts, font_paths = load_fonts()
        canvas = three_stop_gradient((width, height), (2, 8, 17), (14, 24, 45), (8, 17, 32))
        add_radial_light(canvas, (790, 820), 520, (122, 153, 196), 104)
        add_radial_light(canvas, (650, 660), 740, (38, 53, 83), 42)
        add_vignette(canvas, 104)
        place_portrait(canvas, project_path(config["avatar"]))
        draw_text_block(canvas, config, fonts, colors)

    output_path = project_path(config["output"])
    output_path.parent.mkdir(parents=True, exist_ok=True)
    canvas.convert("RGB").save(output_path)
    config["_font_paths"] = font_paths
    return output_path


def write_report(config: dict[str, Any], output_path: Path) -> Path:
    episode = str(config.get("episode", "01")).zfill(2)
    report_path = project_path(config.get("outputs", {}).get("cover_check_report", f"work/episode{episode}/cover_check_report.md"))
    report_path.parent.mkdir(parents=True, exist_ok=True)
    font_paths: dict[str, Path] = config.get("_font_paths", {})
    width, height = Image.open(output_path).size
    cover_source = config.get("_cover_source_path") or project_path(config.get("avatar", ""))
    notes = [
        "- Generated locally with Python + Pillow.",
        "- No remote AI image generation was used.",
    ]
    cover_config = config.get("cover") if isinstance(config.get("cover"), dict) else {}
    if str(cover_config.get("source", "")) == "video_first_frame":
        notes.append("- The cover image was extracted from the episode video first frame.")
    else:
        notes.append("- The portrait was only scaled, positioned, softly shadowed, and edge-blended.")
    lines = [
        f"# Episode {episode} Cover Check Report",
        "",
        f"- Cover size: {width} x {height}",
        f"- Cover source: {cover_source}",
        "- Fonts:",
        f"  - Label: {font_paths.get('label')}",
        f"  - Title: {font_paths.get('title')}",
        f"  - Subtitle: {font_paths.get('subtitle')}",
        f"  - Author: {font_paths.get('author')}",
        f"- Title text: {config['title']}",
        f"- Subtitle text: {config['subtitle']}",
        f"- Author text: {config['author']}",
        f"- Output file: {output_path}",
        "",
        "Notes:",
        *notes,
    ]
    report_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return report_path


def main() -> None:
    args = parse_args()
    config = load_config(args.config)
    if args.title is not None:
        config["title"] = args.title
    if args.subtitle is not None:
        config["subtitle"] = args.subtitle
    if args.output is not None:
        config["output"] = str(args.output)

    output_path = render_cover(config)
    report_path = write_report(config, output_path)
    font_paths = config.get("_font_paths", {})
    cover_source = config.get("_cover_source_path") or project_path(config.get("avatar", ""))
    print(f"Cover source: {cover_source}")
    print("Fonts:")
    for name in ("label", "title", "subtitle", "author"):
        print(f"  {name}: {font_paths[name]}")
    print(f"Output: {output_path}")
    print(f"Report: {report_path}")


if __name__ == "__main__":
    main()
