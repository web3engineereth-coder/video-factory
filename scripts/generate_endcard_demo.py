#!/usr/bin/env python
from __future__ import annotations

import math
import shutil
import subprocess
import tempfile
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont


ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "output" / "endcard01.mp4"
CANVAS_SIZE = (1080, 1920)
FPS = 30
DURATION = 1.8

TITLE = "沈柳名"
SUBTITLE = "向内探索，向外构建"
BRAND = "INLOOK"

FONT_DIR = ROOT / "assets" / "fonts"
AUDIO = ROOT / "assets" / "audio" / "end_whoosh.wav"

FONT_CANDIDATES = {
    "Chinese title": [
        "SourceHanSansSC-Heavy.otf",
        "SourceHanSansSC-Bold.otf",
        "SourceHanSansSC-Medium.otf",
    ],
    "Chinese body": [
        "SourceHanSansSC-Regular.otf",
        "SourceHanSansSC-Normal.otf",
        "SourceHanSansSC-Medium.otf",
    ],
    "Latin": [
        "NotoSans-Regular.ttf",
        "SourceHanSansSC-Regular.otf",
    ],
}


def require_ffmpeg() -> None:
    if shutil.which("ffmpeg") is None:
        raise SystemExit("Missing required command: ffmpeg. Install it first, for example: brew install ffmpeg")


def font_error(usage: str, candidates: list[str]) -> str:
    candidate_lines = "\n".join(f"  - assets/fonts/{filename}" for filename in candidates)
    existing = sorted(path.name for path in FONT_DIR.iterdir() if path.is_file()) if FONT_DIR.exists() else []
    existing_lines = "\n".join(f"  - assets/fonts/{filename}" for filename in existing) if existing else "  (none)"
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
        path = FONT_DIR / filename
        if path.exists():
            return path
    raise SystemExit(font_error(usage, candidates))


def hex_to_rgb(value: str) -> tuple[int, int, int]:
    value = value.lstrip("#")
    return tuple(int(value[index : index + 2], 16) for index in (0, 2, 4))


def mix(a: int, b: int, amount: float) -> int:
    return round(a * (1 - amount) + b * amount)


def text_bbox(text: str, font: ImageFont.FreeTypeFont) -> tuple[int, int, int, int]:
    probe = ImageDraw.Draw(Image.new("RGBA", (10, 10)))
    return probe.textbbox((0, 0), text, font=font)


def spaced_text_size(text: str, font: ImageFont.FreeTypeFont, letter_spacing: int) -> tuple[int, int]:
    probe = ImageDraw.Draw(Image.new("RGBA", (10, 10)))
    widths: list[int] = []
    heights: list[int] = []
    for char in text:
        box = probe.textbbox((0, 0), char, font=font)
        widths.append(box[2] - box[0])
        heights.append(box[3] - box[1])
    return sum(widths) + letter_spacing * max(0, len(text) - 1), max(heights)


def draw_spaced_text(
    draw: ImageDraw.ImageDraw,
    xy: tuple[int, int],
    text: str,
    font: ImageFont.FreeTypeFont,
    fill: tuple[int, int, int, int],
    letter_spacing: int,
) -> None:
    x, y = xy
    for char in text:
        draw.text((x, y), char, font=font, fill=fill)
        box = draw.textbbox((0, 0), char, font=font)
        x += box[2] - box[0] + letter_spacing


def create_background(path: Path) -> None:
    width, height = CANVAS_SIZE
    top = hex_to_rgb("#0B1220")
    middle = hex_to_rgb("#172033")
    bottom = hex_to_rgb("#2A303A")
    image = Image.new("RGB", CANVAS_SIZE)
    pixels = image.load()
    center_x, center_y = width / 2, height * 0.47
    max_dist = math.hypot(width / 2, height / 2)

    for y in range(height):
        v = y / (height - 1)
        if v < 0.52:
            amount = v / 0.52
            base = tuple(mix(top[i], middle[i], amount) for i in range(3))
        else:
            amount = (v - 0.52) / 0.48
            base = tuple(mix(middle[i], bottom[i], amount) for i in range(3))
        for x in range(width):
            dist = math.hypot(x - center_x, y - center_y) / max_dist
            vignette = max(0.0, dist - 0.36) * 0.34
            pixels[x, y] = tuple(max(0, min(255, round(channel * (1 - vignette)))) for channel in base)
    image.save(path)


def create_glow(path: Path) -> None:
    width, height = CANVAS_SIZE
    image = Image.new("RGBA", CANVAS_SIZE, (0, 0, 0, 0))
    pixels = image.load()
    center_x, center_y = width / 2, 805
    max_dist = math.hypot(width / 2, height / 2)
    glow_color = hex_to_rgb("#334155")

    for y in range(height):
        for x in range(width):
            dist = math.hypot(x - center_x, y - center_y) / max_dist
            alpha = max(0.0, 1 - dist * 3.1) ** 2
            pixels[x, y] = (*glow_color, round(alpha * 72))
    image.save(path)


def create_text_layer(
    path: Path,
    text: str,
    font_path: Path,
    size: int,
    color: str,
    alpha: int = 255,
    letter_spacing: int = 0,
) -> Path:
    font = ImageFont.truetype(str(font_path), size)
    padding = 36
    if letter_spacing:
        text_width, text_height = spaced_text_size(text, font, letter_spacing)
    else:
        left, top, right, bottom = text_bbox(text, font)
        text_width, text_height = right - left, bottom - top

    layer = Image.new("RGBA", (text_width + padding * 2, text_height + padding * 2), (0, 0, 0, 0))
    draw = ImageDraw.Draw(layer)
    if letter_spacing:
        draw_spaced_text(draw, (padding, padding), text, font, (*hex_to_rgb(color), alpha), letter_spacing)
    else:
        left, top, _, _ = text_bbox(text, font)
        draw.text((padding - left, padding - top), text, font=font, fill=(*hex_to_rgb(color), alpha))
    layer.save(path)
    return path


def create_line_layer(path: Path, width: int, alpha: int) -> Path:
    layer = Image.new("RGBA", (width + 20, 12), (0, 0, 0, 0))
    draw = ImageDraw.Draw(layer)
    draw.line((10, 6, width + 10, 6), fill=(*hex_to_rgb("#E5E7EB"), alpha), width=2)
    layer.save(path)
    return path


def render_assets(workdir: Path) -> dict[str, Path | str]:
    title_font = choose_font("Chinese title")
    subtitle_font = choose_font("Chinese body")
    brand_font = choose_font("Latin")
    paths = {
        "background": workdir / "background.png",
        "glow": workdir / "glow.png",
        "title": workdir / "title.png",
        "line_top": workdir / "line_top.png",
        "line_mid": workdir / "line_mid.png",
        "subtitle": workdir / "subtitle.png",
        "brand": workdir / "brand.png",
        "title_font": title_font,
        "subtitle_font": subtitle_font,
        "brand_font": brand_font,
    }
    create_background(paths["background"])  # type: ignore[arg-type]
    create_glow(paths["glow"])  # type: ignore[arg-type]
    create_text_layer(paths["title"], TITLE, title_font, 97, "#F8FAFC", letter_spacing=9)  # type: ignore[arg-type]
    create_line_layer(paths["line_top"], 120, 77)  # type: ignore[arg-type]
    create_line_layer(paths["line_mid"], 120, 89)  # type: ignore[arg-type]
    create_text_layer(paths["subtitle"], SUBTITLE, subtitle_font, 42, "#D1D5DB")  # type: ignore[arg-type]
    create_text_layer(paths["brand"], BRAND, brand_font, 32, "#CBD5E1", alpha=191, letter_spacing=9)  # type: ignore[arg-type]
    return paths


def video_filter(audio_input_index: int, has_audio: bool) -> tuple[str, list[str]]:
    progress_title = "min(max((t-0.15)/0.60\\,0)\\,1)"
    progress_subtitle = "min(max((t-0.45)/0.50\\,0)\\,1)"
    progress_line = "max(min(max((t-0.20)/0.50\\,0)\\,1)\\,0.01)"
    filters = [
        "[0:v]format=rgba[bg]",
        "[1:v]format=rgba,fade=t=in:st=0:d=0.25:alpha=1[glow]",
        "[2:v]format=rgba,fade=t=in:st=0.15:d=0.60:alpha=1,fade=t=out:st=1.55:d=0.25:alpha=1[title]",
        f"[3:v]format=rgba,crop=w='iw*{progress_line}':h=ih:x='(iw-iw*{progress_line})/2':y=0,fade=t=out:st=1.55:d=0.25:alpha=1[line_top]",
        f"[4:v]format=rgba,crop=w='iw*{progress_line}':h=ih:x='(iw-iw*{progress_line})/2':y=0,fade=t=out:st=1.55:d=0.25:alpha=1[line_mid]",
        "[5:v]format=rgba,fade=t=in:st=0.45:d=0.50:alpha=1,fade=t=out:st=1.55:d=0.25:alpha=1[subtitle]",
        "[6:v]format=rgba,fade=t=in:st=0.65:d=0.40:alpha=1,fade=t=out:st=1.55:d=0.25:alpha=1[brand]",
        "[bg][glow]overlay=0:0:format=auto[v0]",
        "[v0][line_top]overlay=x=(W-w)/2:y=706-h/2:format=auto[v1]",
        f"[v1][title]overlay=x=(W-w)/2:y=800-h/2+18*(1-{progress_title}):format=auto[v2]",
        f"[v2][subtitle]overlay=x=(W-w)/2:y=910-h/2+12*(1-{progress_subtitle}):format=auto[v3]",
        "[v3][line_mid]overlay=x=(W-w)/2:y=968-h/2:format=auto[v4]",
        "[v4][brand]overlay=x=(W-w)/2:y=1020-h/2:format=auto,format=yuv420p[v]",
    ]
    maps = ["-map", "[v]"]
    if has_audio:
        filters.append(f"[{audio_input_index}:a]volume=0.40[a]")
        maps += ["-map", "[a]"]
    else:
        maps += ["-map", f"{audio_input_index}:a"]
    return ";".join(filters), maps


def run_ffmpeg(paths: dict[str, Path | str]) -> bool:
    require_ffmpeg()
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    inputs = ["ffmpeg", "-y", "-hide_banner"]
    for key in ["background", "glow", "title", "line_top", "line_mid", "subtitle", "brand"]:
        inputs += ["-loop", "1", "-t", f"{DURATION:.3f}", "-i", str(paths[key])]

    has_audio = AUDIO.exists()
    if has_audio:
        inputs += ["-i", str(AUDIO)]
    else:
        inputs += ["-f", "lavfi", "-t", f"{DURATION:.3f}", "-i", "anullsrc=channel_layout=stereo:sample_rate=44100"]

    filter_complex, maps = video_filter(audio_input_index=7, has_audio=has_audio)
    cmd = inputs + [
        "-filter_complex",
        filter_complex,
        *maps,
        "-t",
        f"{DURATION:.3f}",
        "-r",
        str(FPS),
        "-c:v",
        "h264_videotoolbox",
        "-b:v",
        "6M",
        "-c:a",
        "aac",
        "-shortest",
        "-pix_fmt",
        "yuv420p",
        "-movflags",
        "+faststart",
        str(OUTPUT),
    ]

    result = subprocess.run(cmd, cwd=ROOT, text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=False)
    if result.returncode == 0:
        return has_audio

    fallback = cmd.copy()
    codec_index = fallback.index("h264_videotoolbox")
    fallback[codec_index : codec_index + 3] = ["libx264", "-preset", "medium", "-crf", "20"]
    fallback_result = subprocess.run(
        fallback,
        cwd=ROOT,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        check=False,
    )
    if fallback_result.returncode != 0:
        raise SystemExit(fallback_result.stderr.strip() or result.stderr.strip() or "ffmpeg failed")
    return has_audio


def main() -> None:
    with tempfile.TemporaryDirectory(prefix="endcard_demo_") as temp:
        paths = render_assets(Path(temp))
        audio_mixed = run_ffmpeg(paths)

    print(f"Output: {OUTPUT}")
    print(f"Duration: {DURATION:.1f}s")
    print(f"Title font: {paths['title_font']}")
    print(f"Subtitle font: {paths['subtitle_font']}")
    print(f"Brand font: {paths['brand_font']}")
    print(f"Audio mixed: {'yes' if audio_mixed else 'no'}")


if __name__ == "__main__":
    main()
