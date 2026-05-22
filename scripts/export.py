#!/usr/bin/env python
from __future__ import annotations

import argparse
import json
import math
import re
import shutil
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont


ROOT = Path(__file__).resolve().parents[1]
FONTS_DIR = ROOT / "assets" / "fonts"
DEFAULT_SIZE = (1080, 1920)
FONT_CANDIDATES = [
    "SourceHanSansSC-Heavy.otf",
    "SourceHanSansSC-Bold.otf",
    "SourceHanSansSC-Medium.otf",
    "SourceHanSansSC-Regular.otf",
]
TIME_PATTERN = re.compile(
    r"(?P<h>\d{2}):(?P<m>\d{2}):(?P<s>\d{2})[,.](?P<ms>\d{3})\s+-->\s+"
    r"(?P<h2>\d{2}):(?P<m2>\d{2}):(?P<s2>\d{2})[,.](?P<ms2>\d{3})"
)


@dataclass(frozen=True)
class SubtitleCue:
    start: float
    end: float
    text: str


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Export one vertical final.mp4 from raw.mp4.")
    parser.add_argument("video_dir", type=Path, help="Path like videos/2026-05-18 ChatGPT Plus 免费了 先别激动.")
    parser.add_argument("--no-subtitles", action="store_true", help="Do not burn subtitles.srt even if it exists.")
    parser.add_argument(
        "--landscape-mode",
        choices=["blur", "crop"],
        default="blur",
        help="How to handle non-vertical raw.mp4. Default: blur.",
    )
    return parser.parse_args()


def project_path(path: Path) -> Path:
    return path if path.is_absolute() else ROOT / path


def display_path(path: Path) -> str:
    try:
        return path.relative_to(ROOT).as_posix()
    except ValueError:
        return str(path)


def require_binary(name: str) -> None:
    if shutil.which(name) is None:
        raise SystemExit(f"Missing required command: {name}. Install it first, for example: brew install ffmpeg")


def run(cmd: list[str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(cmd, cwd=ROOT, text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=False)


def has_ffmpeg_filter(name: str) -> bool:
    result = run(["ffmpeg", "-hide_banner", "-filters"])
    if result.returncode != 0:
        return False
    return any(line.split()[1:2] == [name] for line in result.stdout.splitlines())


def probe_size(path: Path) -> tuple[int, int]:
    result = run(
        [
            "ffprobe",
            "-v",
            "error",
            "-select_streams",
            "v:0",
            "-show_entries",
            "stream=width,height",
            "-of",
            "json",
            str(path),
        ]
    )
    if result.returncode != 0:
        raise SystemExit(result.stderr.strip() or f"Could not probe video: {path}")
    data = json.loads(result.stdout)
    stream = data.get("streams", [{}])[0]
    return int(stream["width"]), int(stream["height"])


def probe_audio_stream(path: Path) -> bool:
    result = run(
        [
            "ffprobe",
            "-v",
            "error",
            "-select_streams",
            "a",
            "-show_entries",
            "stream=index",
            "-of",
            "json",
            str(path),
        ]
    )
    if result.returncode != 0:
        return False
    data = json.loads(result.stdout or "{}")
    return bool(data.get("streams"))


def filter_value(value: str) -> str:
    return value.replace("\\", "\\\\").replace(":", r"\:").replace("'", r"\'")


def choose_font() -> Path:
    for name in FONT_CANDIDATES:
        path = FONTS_DIR / name
        if path.exists():
            return path
    existing = sorted(path for path in FONTS_DIR.iterdir() if path.is_file()) if FONTS_DIR.exists() else []
    if existing:
        return existing[0]
    raise SystemExit("Missing subtitle font in assets/fonts/")


def subtitle_filter(srt_path: Path) -> str:
    style = ",".join(
        [
            "FontName=Source Han Sans SC",
            "FontSize=13",
            "PrimaryColour=&H00FFFFFF",
            "OutlineColour=&H00000000",
            "BorderStyle=1",
            "Outline=1.8",
            "Shadow=0.5",
            "Alignment=2",
            "MarginV=300",
        ]
    )
    return (
        f"subtitles=filename='{filter_value(str(srt_path))}':"
        f"fontsdir='{filter_value(str(FONTS_DIR))}':"
        f"force_style='{style.replace(',', r'\\,')}'"
    )


def parse_timestamp(h: str, m: str, s: str, ms: str) -> float:
    return int(h) * 3600 + int(m) * 60 + int(s) + int(ms) / 1000.0


def parse_srt(path: Path) -> list[SubtitleCue]:
    blocks = re.split(r"\n\s*\n", path.read_text(encoding="utf-8").replace("\r\n", "\n").strip())
    cues: list[SubtitleCue] = []
    for block in blocks:
        lines = [line.strip() for line in block.splitlines() if line.strip()]
        if len(lines) < 2:
            continue
        time_line = lines[1] if lines[0].isdigit() and len(lines) >= 2 else lines[0]
        text_lines = lines[2:] if lines[0].isdigit() and len(lines) >= 3 else lines[1:]
        match = TIME_PATTERN.match(time_line)
        if not match:
            continue
        text = "\n".join(text_lines).strip()
        if not text:
            continue
        cues.append(
            SubtitleCue(
                start=parse_timestamp(match["h"], match["m"], match["s"], match["ms"]),
                end=parse_timestamp(match["h2"], match["m2"], match["s2"], match["ms2"]),
                text=text,
            )
        )
    return cues


def scale_cues(cues: list[SubtitleCue], speed: float) -> list[SubtitleCue]:
    if math.isclose(speed, 1.0, rel_tol=1e-4, abs_tol=1e-4):
        return cues
    return [
        SubtitleCue(
            start=cue.start / speed,
            end=cue.end / speed,
            text=cue.text,
        )
        for cue in cues
    ]


def text_size(draw: ImageDraw.ImageDraw, text: str, font: ImageFont.FreeTypeFont) -> tuple[int, int]:
    box = draw.textbbox((0, 0), text, font=font, stroke_width=max(2, font.size // 18))
    return box[2] - box[0], box[3] - box[1]


def wrap_text(draw: ImageDraw.ImageDraw, text: str, font: ImageFont.FreeTypeFont, max_width: int) -> list[str]:
    lines: list[str] = []
    current = ""
    for char in text:
        if char == "\n":
            if current:
                lines.append(current)
                current = ""
            continue
        trial = current + char
        if not current or text_size(draw, trial, font)[0] <= max_width:
            current = trial
        else:
            lines.append(current)
            current = char
    if current:
        lines.append(current)
    return lines or [text]


def render_subtitle_images(
    cues: list[SubtitleCue],
    temp_dir: Path,
    size: tuple[int, int],
    subtitle_style: dict,
) -> list[Path]:
    font_path = choose_font()
    font_size = int(subtitle_style.get("font_size", 56) or 56)
    primary_color = subtitle_style.get("primary_color", "#FFFFFF")
    stroke_color = subtitle_style.get("stroke_color", "#000000")
    stroke_width = int(subtitle_style.get("stroke_width", 3) or 3)
    font = ImageFont.truetype(str(font_path), size=font_size)
    max_width = size[0] - 120
    image_paths: list[Path] = []
    for index, cue in enumerate(cues, start=1):
        canvas = Image.new("RGBA", size, (0, 0, 0, 0))
        draw = ImageDraw.Draw(canvas)
        lines = wrap_text(draw, cue.text, font, max_width)
        line_gap = max(12, font.size // 4)
        line_heights = [text_size(draw, line, font)[1] for line in lines]
        block_height = sum(line_heights) + max(0, len(lines) - 1) * line_gap
        y = size[1] - 300 - block_height
        for line, height in zip(lines, line_heights, strict=True):
            width, _ = text_size(draw, line, font)
            x = (size[0] - width) // 2
            draw.text(
                (x, y),
                line,
                font=font,
                fill=primary_color,
                stroke_width=stroke_width,
                stroke_fill=stroke_color,
            )
            y += height + line_gap
        image_path = temp_dir / f"subtitle_{index:04d}.png"
        canvas.save(image_path, "PNG")
        image_paths.append(image_path)
    return image_paths


def build_base_video_filter(
    width: int,
    height: int,
    target_size: tuple[int, int],
    srt_path: Path | None,
    landscape_mode: str,
) -> tuple[str, str]:
    target = f"{target_size[0]}:{target_size[1]}"
    if width < height or landscape_mode == "crop":
        video_filter = f"[0:v]scale={target}:force_original_aspect_ratio=increase,crop={target},setsar=1"
    else:
        video_filter = (
            "[0:v]split=2[bg][fg];"
            f"[bg]scale={target}:force_original_aspect_ratio=increase,crop={target},"
            "gblur=sigma=28,eq=brightness=-0.08:saturation=0.85[bg];"
            f"[fg]scale={target}:force_original_aspect_ratio=decrease[fg];"
            "[bg][fg]overlay=(W-w)/2:(H-h)/2,setsar=1"
        )
    if srt_path is not None:
        video_filter += "," + subtitle_filter(srt_path)
    return video_filter + ",format=yuv420p[vbase]", "[vbase]"


def build_overlay_subtitle_filters(
    cues: list[SubtitleCue],
    image_input_start: int,
    base_label: str,
) -> tuple[list[str], str]:
    filters: list[str] = []
    current = base_label
    for index, cue in enumerate(cues, start=1):
        next_label = "[v]" if index == len(cues) else f"[vsub{index}]"
        image_label = f"[{image_input_start + index - 1}:v]"
        filters.append(
            f"{current}{image_label}overlay=0:0:enable='between(t,{cue.start:.3f},{cue.end:.3f})'{next_label}"
        )
        current = next_label
    return filters, current


def atempo_chain(speed: float) -> str:
    if math.isclose(speed, 1.0, rel_tol=1e-4, abs_tol=1e-4):
        return "atempo=1.0"
    filters: list[str] = []
    remaining = speed
    while remaining > 2.0:
        filters.append("atempo=2.0")
        remaining /= 2.0
    while remaining < 0.5:
        filters.append("atempo=0.5")
        remaining /= 0.5
    filters.append(f"atempo={remaining:.5f}")
    return ",".join(filters)


def main() -> None:
    args = parse_args()
    require_binary("ffmpeg")
    require_binary("ffprobe")

    video_dir = project_path(args.video_dir)
    raw_path = video_dir / "raw.mp4"
    srt_path = video_dir / "subtitles.srt"
    output_path = video_dir / "final.mp4"
    meta_path = video_dir / "meta.json"

    if not raw_path.exists():
        raise SystemExit(f"Missing raw video: {raw_path}")
    meta = {}
    if meta_path.exists():
        try:
            meta = json.loads(meta_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            meta = {}

    voice_meta = meta.get("voice", {}) if isinstance(meta, dict) else {}
    music_meta = meta.get("music", {}) if isinstance(meta, dict) else {}
    editing_meta = meta.get("editing", {}) if isinstance(meta, dict) else {}
    output_meta = meta.get("output", {}) if isinstance(meta, dict) else {}
    subtitle_style = meta.get("subtitle_style", {}) if isinstance(meta, dict) else {}

    voice_path = video_dir / str(voice_meta.get("output", "voice.wav"))
    has_voice = bool(voice_meta.get("enabled", True)) and voice_path.exists() and voice_path.stat().st_size > 0
    music_path_text = str(music_meta.get("path", "")).strip()
    music_path = ROOT / music_path_text if music_path_text else None
    has_bgm = bool(music_meta.get("enabled", True)) and music_path is not None and music_path.exists()
    raw_has_audio = probe_audio_stream(raw_path)
    video_speed = float(editing_meta.get("video_speed", 1.0) or 1.0)
    voice_volume = float(voice_meta.get("volume", 1.0) or 1.0)
    bgm_volume = float(music_meta.get("volume", 0.08) or 0.08)
    out_width = int(output_meta.get("width", DEFAULT_SIZE[0]))
    out_height = int(output_meta.get("height", DEFAULT_SIZE[1]))
    out_fps = int(output_meta.get("fps", 30))

    subtitles_requested = srt_path.exists() and srt_path.stat().st_size > 0 and not args.no_subtitles
    burn_subtitles = subtitles_requested and has_ffmpeg_filter("subtitles")
    render_subtitles = subtitles_requested and not burn_subtitles
    width, height = probe_size(raw_path)

    with tempfile.TemporaryDirectory(prefix="subtitle_frames_") as temp_name:
        temp_dir = Path(temp_name)
        cues: list[SubtitleCue] = []
        subtitle_images: list[Path] = []
        if render_subtitles:
            cues = scale_cues(parse_srt(srt_path), video_speed)
            subtitle_images = render_subtitle_images(cues, temp_dir, (out_width, out_height), subtitle_style)

        base_video_filter, base_label = build_base_video_filter(
            width,
            height,
            (out_width, out_height),
            srt_path if burn_subtitles else None,
            args.landscape_mode,
        )
        if not math.isclose(video_speed, 1.0, rel_tol=1e-4, abs_tol=1e-4):
            base_video_filter = base_video_filter.replace(",format=yuv420p[vbase]", f",setpts=PTS/{video_speed:.5f},format=yuv420p[vbase]")

        output_path.parent.mkdir(parents=True, exist_ok=True)
        cmd = [
            "ffmpeg",
            "-y",
            "-hide_banner",
            "-i",
            str(raw_path),
        ]
        audio_input_index = 1
        if has_voice:
            cmd.extend(["-i", str(voice_path)])
            voice_index = audio_input_index
            audio_input_index += 1
        else:
            voice_index = None
        if has_bgm and music_path is not None:
            cmd.extend(["-stream_loop", "-1", "-i", str(music_path)])
            bgm_index = audio_input_index
            audio_input_index += 1
        else:
            bgm_index = None
        if not has_voice and not raw_has_audio and not has_bgm:
            cmd.extend(["-f", "lavfi", "-i", "anullsrc=channel_layout=mono:sample_rate=44100"])
            silent_index = audio_input_index
            audio_input_index += 1
        else:
            silent_index = None
        image_input_start = audio_input_index
        for image_path in subtitle_images:
            cmd.extend(["-loop", "1", "-i", str(image_path)])
            audio_input_index += 1

        audio_filters: list[str] = []
        if voice_index is not None:
            audio_filters.append(f"[{voice_index}:a]volume={voice_volume:.4f}[amain]")
        elif raw_has_audio:
            chain = ""
            if not math.isclose(video_speed, 1.0, rel_tol=1e-4, abs_tol=1e-4):
                chain += atempo_chain(video_speed)
            if not math.isclose(voice_volume, 1.0, rel_tol=1e-4, abs_tol=1e-4):
                chain = f"{chain},{'volume=' + format(voice_volume, '.4f')}" if chain else f"volume={voice_volume:.4f}"
            if chain:
                audio_filters.append(f"[0:a]{chain}[amain]")
            else:
                audio_filters.append("[0:a]anull[amain]")
        elif silent_index is not None:
            audio_filters.append(f"[{silent_index}:a]anull[amain]")
        if bgm_index is not None:
            audio_filters.append(f"[{bgm_index}:a]volume={bgm_volume:.4f}[abgm]")
        labels = "".join(audio_filters)
        if audio_filters:
            if "[amain]" in labels and "[abgm]" in labels:
                audio_filters.append("[amain][abgm]amix=inputs=2:duration=first:dropout_transition=0[aout]")
            elif "[amain]" in labels:
                audio_filters.append("[amain]anull[aout]")
            elif "[abgm]" in labels:
                audio_filters.append("[abgm]anull[aout]")

        filter_parts = [base_video_filter]
        if subtitle_images:
            overlay_filters, _ = build_overlay_subtitle_filters(cues, image_input_start, base_label)
            filter_parts.extend(overlay_filters)
        else:
            filter_parts.append(f"{base_label}null[v]")
        filter_parts.extend(audio_filters)

        cmd.extend(["-filter_complex", ";".join(filter_parts), "-map", "[v]"])
        if audio_filters:
            cmd.extend(["-map", "[aout]"])
        elif raw_has_audio:
            cmd.extend(["-map", "0:a?"])
        cmd.extend(
            [
                "-r",
                str(out_fps),
                "-c:v",
                "libx264",
                "-preset",
                "medium",
                "-crf",
                "20",
                "-c:a",
                "aac",
                "-b:a",
                "160k",
                "-shortest",
                "-movflags",
                "+faststart",
                str(output_path),
            ]
        )
        result = run(cmd)
        if result.returncode != 0:
            raise SystemExit(result.stderr.strip() or "ffmpeg export failed")

    print(f"created: {display_path(output_path)}")


if __name__ == "__main__":
    main()
