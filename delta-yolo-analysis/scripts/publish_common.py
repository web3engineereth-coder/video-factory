"""Publish pipeline helpers (no voice-lab / no TTS)."""

from __future__ import annotations

import re
import shutil
import subprocess
from pathlib import Path

from pipeline_common import PROJECT_ROOT, output_root, write_json

TARGET_W = 1080
TARGET_H = 1920
SPEED = 1.25

FORMAL_VOICEOVER_SCRIPT = """我让 AI 看了两段三角洲对战视频。

你看，它确实能把画面里的人物框出来。

但这里有个关键问题。

现在 YOLO 识别到的是 person，
也就是普通的人形目标。

它并不知道谁是敌人，
也不知道这是三角洲里的战斗场景。

所以这一步，只能说明：
目标检测流程跑通了。

如果真的想让 AI 识别敌人，
下一步就要自己截帧，
把敌人一个个标出来，
再训练一个专属的 enemy 模型。

这才是 AI 真正进入游戏视频分析的开始。"""

SECTION_SUBTITLES = [
    (0.0, 3.0, "我让 AI 看三角洲对战视频"),
    (3.0, 10.0, "它确实能把人物框出来"),
    (10.0, 18.0, "但它识别的是 person，不是真正的敌人"),
    (18.0, 28.0, "这只能说明目标检测跑通了"),
    (28.0, 38.0, "下一步要训练 enemy 专属模型"),
    (38.0, 45.0, "这才是 AI 真正理解游戏画面的开始"),
]

# 全片统一 1.25x
TIMELINE = [
    {"id": "hook", "duration": 3.0, "speed": SPEED, "source": "best"},
    {"id": "v1_show", "duration": 7.0, "speed": SPEED, "source": "video_01"},
    {"id": "v2_show", "duration": 8.0, "speed": SPEED, "source": "video_02"},
    {"id": "cross", "duration": 10.0, "speed": SPEED, "source": "cross"},
    {"id": "conclude", "duration": 10.0, "speed": SPEED, "source": "mix"},
    {"id": "outro", "duration": 7.0, "speed": SPEED, "source": "best", "zoom": 1.06},
]


def require_ffmpeg() -> str:
    path = shutil.which("ffmpeg")
    if not path:
        raise SystemExit("ffmpeg not found in PATH.")
    return path


def probe_duration(path: Path) -> float:
    ffprobe = shutil.which("ffprobe")
    if not ffprobe or not path.is_file():
        return 0.0
    cmd = [
        ffprobe,
        "-v",
        "error",
        "-show_entries",
        "format=duration",
        "-of",
        "default=noprint_wrappers=1:nokey=1",
        str(path),
    ]
    result = subprocess.run(cmd, capture_output=True, text=True, check=False)
    try:
        return float(result.stdout.strip())
    except ValueError:
        return 0.0


def probe_fps(report: dict, fallback: float = 24.0) -> float:
    fps = report.get("fps")
    return float(fps) if fps else fallback


def load_report(path: Path) -> dict:
    if path.is_file():
        import json

        return json.loads(path.read_text(encoding="utf-8"))
    return {}


def write_formal_script(path: Path | None = None) -> Path:
    target = path or (output_root() / "voiceover_script.txt")
    target.write_text(FORMAL_VOICEOVER_SCRIPT.strip() + "\n", encoding="utf-8")
    return target


def resolve_voiceover_only_local() -> tuple[Path | None, bool]:
    """Only accept manually placed output/voiceover.wav. No TTS, no voice-lab."""
    wav = output_root() / "voiceover.wav"
    if wav.is_file() and wav.stat().st_size > 1024:
        return wav, False
    return None, True


def best_window_start(
    counts: list[int],
    fps: float,
    source_seconds: float,
    *,
    min_det: int = 0,
) -> float:
    if not counts or fps <= 0:
        return 0.0
    need = max(1, int(source_seconds * fps))
    if need >= len(counts):
        return max(0.0, (len(counts) - need) / fps / 2)
    step = max(1, int(fps / 2))
    best_i, best_score = 0, -1
    for i in range(0, len(counts) - need + 1, step):
        window = counts[i : i + need]
        if min_det and max(window) < min_det:
            continue
        score = sum(window)
        if score > best_score:
            best_score = score
            best_i = i
    if best_score < 0:
        return min(len(counts) / fps * 0.1, 5.0)
    return best_i / fps


def uniform_window_start(report: dict, source_seconds: float, segment_index: int = 0) -> float:
    """Fallback: evenly spaced segments when detection scores are weak."""
    counts = report.get("per_frame_detection_counts") or []
    fps = probe_fps(report)
    total = len(counts) / fps if counts and fps else probe_duration(
        Path(report.get("input_video", ""))
    )
    if total <= source_seconds:
        return 0.0
    span = max(0.0, total - source_seconds)
    return span * (segment_index / max(segment_index + 1, 3))


def pick_global_best_start(reports: dict[str, dict], source_seconds: float) -> tuple[str, float]:
    best_slot, best_start, best_score = "video_01", 0.0, -1.0
    for slot, report in reports.items():
        counts = report.get("per_frame_detection_counts") or []
        fps = probe_fps(report)
        start = best_window_start(counts, fps, source_seconds, min_det=1)
        need = max(1, int(source_seconds * fps))
        idx = int(start * fps)
        score = sum(counts[idx : idx + need]) if counts else 0
        if score > best_score:
            best_score = score
            best_start = start
            best_slot = slot
    return best_slot, best_start


def crop_speed_filter(speed: float, zoom: float = 1.0) -> str:
    base = f"scale=-1:{TARGET_H},crop={TARGET_W}:{TARGET_H}:(iw-{TARGET_W})/2:0"
    if zoom != 1.0:
        zw, zh = int(TARGET_W * zoom), int(TARGET_H * zoom)
        base = f"scale={zw}:{zh},crop={TARGET_W}:{TARGET_H}:(iw-{TARGET_W})/2:(ih-{TARGET_H})/2"
    return f"{base},setpts=PTS/{speed}"


def extract_clip(
    *,
    annotated: Path,
    original: Path,
    start: float,
    source_duration: float,
    speed: float,
    output: Path,
    game_volume: float = 0.25,
    zoom: float = 1.0,
) -> None:
    ffmpeg = require_ffmpeg()
    output.parent.mkdir(parents=True, exist_ok=True)
    vf = crop_speed_filter(speed, zoom)
    has_audio = _has_audio(original)
    cmd = [ffmpeg, "-y", "-ss", f"{start:.3f}", "-i", str(annotated), "-t", f"{source_duration:.3f}"]
    if has_audio:
        cmd.extend(
            [
                "-ss",
                f"{start:.3f}",
                "-i",
                str(original),
                "-map",
                "0:v:0",
                "-map",
                "1:a:0",
                "-vf",
                vf,
                "-af",
                f"volume={game_volume},atempo={speed}",
            ]
        )
    else:
        cmd.extend(["-map", "0:v:0", "-vf", vf, "-an"])
    cmd.extend(
        [
            "-c:v",
            "libx264",
            "-preset",
            "fast",
            "-crf",
            "20",
            "-pix_fmt",
            "yuv420p",
        ]
    )
    if has_audio:
        cmd.extend(["-c:a", "aac", "-b:a", "128k", "-shortest"])
    cmd.append(str(output))
    subprocess.run(cmd, check=True)


def _has_audio(path: Path) -> bool:
    ffprobe = shutil.which("ffprobe")
    if not ffprobe or not path.is_file():
        return False
    cmd = [
        ffprobe,
        "-v",
        "error",
        "-select_streams",
        "a",
        "-show_entries",
        "stream=codec_type",
        "-of",
        "csv=p=0",
        str(path),
    ]
    result = subprocess.run(cmd, capture_output=True, text=True, check=False)
    return "audio" in result.stdout


def concat_clips(clips: list[Path], output: Path) -> None:
    ffmpeg = require_ffmpeg()
    list_file = output.parent / "_concat_list.txt"
    lines = [f"file '{c.resolve()}'" for c in clips if c.is_file()]
    if not lines:
        raise RuntimeError("No clips to concatenate.")
    list_file.write_text("\n".join(lines) + "\n", encoding="utf-8")
    subprocess.run(
        [
            ffmpeg,
            "-y",
            "-f",
            "concat",
            "-safe",
            "0",
            "-i",
            str(list_file),
            "-c:v",
            "libx264",
            "-preset",
            "fast",
            "-crf",
            "20",
            "-pix_fmt",
            "yuv420p",
            "-c:a",
            "aac",
            "-b:a",
            "128k",
            str(output),
        ],
        check=True,
    )
    list_file.unlink(missing_ok=True)


def _srt_time(seconds: float) -> str:
    h = int(seconds // 3600)
    m = int((seconds % 3600) // 60)
    s = int(seconds % 60)
    ms = int((seconds % 1) * 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def _wrap_subtitle(text: str, max_len: int = 16) -> str:
    if len(text) <= max_len:
        return text
    parts = re.split(r"([，,。！？；;：:])", text)
    buf, lines = "", []
    for part in parts:
        if not part:
            continue
        if len(buf) + len(part) > max_len and buf:
            lines.append(buf)
            buf = part
        else:
            buf += part
    if buf:
        lines.append(buf)
    return "\n".join(lines[:2])


def generate_subtitles_srt(path: Path, *, total_duration: float) -> None:
    entries: list[tuple[float, float, str]] = []
    for start, end, text in SECTION_SUBTITLES:
        entries.append((start, min(end, total_duration), text))

    lines = [ln.strip() for ln in FORMAL_VOICEOVER_SCRIPT.splitlines() if ln.strip()]
    vo_start, vo_end = 3.0, min(44.5, total_duration - 0.5)
    chunk = (vo_end - vo_start) / max(len(lines), 1)
    for idx, text in enumerate(lines):
        start = vo_start + idx * chunk
        end = min(vo_start + (idx + 1) * chunk - 0.05, vo_end)
        entries.append((start, end, _wrap_subtitle(text)))

    entries.sort(key=lambda x: x[0])
    blocks = [
        f"{i}\n{_srt_time(s)} --> {_srt_time(e)}\n{t}\n"
        for i, (s, e, t) in enumerate(entries, start=1)
    ]
    path.write_text("\n".join(blocks), encoding="utf-8")


def _subtitle_font(size: int):
    from PIL import ImageFont

    for path in (
        "/System/Library/Fonts/STHeiti Medium.ttc",
        "/System/Library/Fonts/PingFang.ttc",
        "/Library/Fonts/Arial Unicode.ttf",
    ):
        if Path(path).is_file():
            return ImageFont.truetype(path, size)
    return ImageFont.load_default()


def _draw_outlined(draw, xy, text, font, *, big: bool = False) -> None:
    x, y = xy
    stroke = 3 if big else 2
    for dx in range(-stroke, stroke + 1):
        for dy in range(-stroke, stroke + 1):
            if dx or dy:
                draw.multiline_text((x + dx, y + dy), text, font=font, fill=(0, 0, 0), align="center")
    draw.multiline_text((x, y), text, font=font, fill=(255, 255, 255), align="center")


def burn_subtitles_pillow(video: Path, output_video: Path) -> None:
    import cv2
    import numpy as np
    from PIL import Image, ImageDraw

    cap = cv2.VideoCapture(str(video))
    fps = cap.get(cv2.CAP_PROP_FPS) or 24.0
    width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    font_big = _subtitle_font(46)
    font_small = _subtitle_font(32)
    lines = [ln.strip() for ln in FORMAL_VOICEOVER_SCRIPT.splitlines() if ln.strip()]
    vo_start, vo_end = 3.0, 44.5
    chunk = (vo_end - vo_start) / max(len(lines), 1)
    narration = [
        (vo_start + i * chunk, vo_start + (i + 1) * chunk - 0.05, _wrap_subtitle(t))
        for i, t in enumerate(lines)
    ]

    writer = cv2.VideoWriter(
        str(output_video),
        cv2.VideoWriter_fourcc(*"mp4v"),
        fps,
        (width, height),
    )
    idx = 0
    while True:
        ok, frame = cap.read()
        if not ok:
            break
        t = idx / fps
        img = Image.fromarray(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB))
        draw = ImageDraw.Draw(img)
        for start, end, text in SECTION_SUBTITLES:
            if start <= t < end:
                bbox = draw.multiline_textbbox((0, 0), text, font=font_big, align="center")
                tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
                _draw_outlined(draw, ((width - tw) // 2, height - th - 180), text, font_big, big=True)
                break
        for start, end, text in narration:
            if start <= t < end:
                bbox = draw.multiline_textbbox((0, 0), text, font=font_small, align="center")
                tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
                _draw_outlined(draw, ((width - tw) // 2, height - th - 300), text, font_small)
                break
        writer.write(cv2.cvtColor(np.asarray(img), cv2.COLOR_RGB2BGR))
        idx += 1
    cap.release()
    writer.release()


def finalize_publish(
    merged_video: Path,
    output: Path,
    *,
    voiceover: Path | None,
    bgm: Path | None,
    bgm_volume: float = 0.18,
    game_volume: float = 0.28,
    voice_volume: float = 1.0,
) -> None:
    ffmpeg = require_ffmpeg()
    work = output.parent / "_publish_work"
    work.mkdir(parents=True, exist_ok=True)
    mixed_audio = work / "publish_audio.m4a"

    inputs = ["-i", str(merged_video.resolve())]
    filters: list[str] = []
    mix: list[str] = []
    idx = 0

    if _has_audio(merged_video):
        filters.append(f"[{idx}:a]volume={game_volume}[game]")
        mix.append("[game]")
        idx += 1

    if bgm and bgm.is_file():
        inputs.extend(["-i", str(bgm.resolve())])
        filters.append(f"[{idx}:a]volume={bgm_volume},aloop=loop=-1:size=2e+09[bgm]")
        mix.append("[bgm]")
        idx += 1

    if voiceover and voiceover.is_file():
        inputs.extend(["-i", str(voiceover.resolve())])
        filters.append(f"[{idx}:a]volume={voice_volume}[voice]")
        mix.append("[voice]")
        idx += 1

    if not mix:
        mixed_audio = None
    elif len(mix) == 1:
        filters.append(f"{mix[0]}aformat=fltp:44100:stereo[outa]")
    else:
        filters.append(
            f"{''.join(mix)}amix=inputs={len(mix)}:duration=first:dropout_transition=2[outa]"
        )

    if mix:
        subprocess.run(
            [
                ffmpeg,
                "-y",
                *inputs,
                "-filter_complex",
                ";".join(filters),
                "-map",
                "[outa]",
                "-c:a",
                "aac",
                "-b:a",
                "192k",
                str(mixed_audio),
            ],
            check=True,
        )

    subbed = work / "video_subbed.mp4"
    burn_subtitles_pillow(merged_video, subbed)

    cmd = [ffmpeg, "-y", "-i", str(subbed.resolve())]
    if mixed_audio and mixed_audio.is_file():
        cmd.extend(["-i", str(mixed_audio.resolve()), "-map", "0:v:0", "-map", "1:a:0", "-shortest"])
    else:
        cmd.extend(["-map", "0:v:0"])
    cmd.extend(
        [
            "-c:v",
            "libx264",
            "-preset",
            "fast",
            "-crf",
            "20",
            "-pix_fmt",
            "yuv420p",
        ]
    )
    if mixed_audio and mixed_audio.is_file():
        cmd.extend(["-c:a", "aac", "-b:a", "192k"])
    cmd.append(str(output.resolve()))
    subprocess.run(cmd, check=True)
