"""Shared helpers for compare episode 02 (vertical publish)."""

from __future__ import annotations

import re
import shutil
import subprocess
from pathlib import Path

from dataset_paths import PROJECT_ROOT
from pipeline_common import VIDEO_EXTENSIONS, ensure_bgm

OUT_DIR = PROJECT_ROOT / "output" / "compare_episode_02"
TARGET_W = 1080
TARGET_H = 1920
CONF = 0.25
COCO_PERSON = 0

DEFAULT_WEIGHTS = PROJECT_ROOT / "yolov8n.pt"
PLAYER_WEIGHTS = PROJECT_ROOT / "runs" / "player" / "player_v1" / "weights" / "best.pt"

VOICEOVER_SCRIPT = """上一条评论区很多人说：

网上有数据集，
自己训练不就行了吗？

我真去训练了一版。

结果很尴尬。

我自己训练出来的 player 模型，
第一版还不如原版 YOLO 稳。

为什么？

因为原版 YOLO 本来就很会识别人。

而我这个模型，
只看过一千多张三角洲截图。

数据少，
场景少，
负样本也不够。

更关键的是：

player 不等于 enemy。

它能识别角色，
不代表它知道谁是敌人。

如果直接把 player 当 enemy，
队友、尸体、UI，
都有可能被误判。

所以自己训练不是一定更强。

AI 识别敌人，
最难的不是看见人，
而是知道谁该打。"""


def require_ffmpeg() -> str:
    path = shutil.which("ffmpeg")
    if not path:
        raise SystemExit("ffmpeg not found in PATH.")
    return path


def resolve_input_video() -> tuple[Path, str]:
    preferred = PROJECT_ROOT / "input" / "video_01.mp4"
    if preferred.is_file():
        return preferred.resolve(), "input/video_01.mp4"
    inp = PROJECT_ROOT / "input"
    candidates = sorted(
        p.resolve()
        for p in inp.iterdir()
        if p.is_file() and p.suffix in VIDEO_EXTENSIONS
    )
    if not candidates:
        raise SystemExit("No input video found under input/")
    return candidates[0], str(candidates[0].relative_to(PROJECT_ROOT))


def resolve_player_weights() -> Path:
    p = PLAYER_WEIGHTS.resolve()
    if not p.is_file() or p.stat().st_size < 1024:
        raise SystemExit(
            f"player_v1 weights missing: {p}\n"
            "Train first; do NOT substitute yolov8n.pt."
        )
    return p


def subtitle_font(size: int):
    from PIL import ImageFont

    for fp in (
        "/System/Library/Fonts/PingFang.ttc",
        "/System/Library/Fonts/STHeiti Medium.ttc",
        "/Library/Fonts/Arial Unicode.ttf",
    ):
        if Path(fp).is_file():
            return ImageFont.truetype(fp, size)
    return ImageFont.load_default()


def draw_text_center(
    img,
    text: str,
    y: int,
    *,
    font_size: int = 48,
    fill=(255, 255, 255),
    stroke=3,
    max_width: int | None = None,
):
    from PIL import ImageDraw

    draw = ImageDraw.Draw(img)
    font = subtitle_font(font_size)
    lines = [text]
    if max_width:
        lines = _wrap_lines(text, font, draw, max_width)
    total_h = sum(draw.textbbox((0, 0), ln, font=font)[3] - draw.textbbox((0, 0), ln, font=font)[1] for ln in lines)
    cy = y
    for ln in lines:
        bbox = draw.textbbox((0, 0), ln, font=font)
        tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
        x = (img.width - tw) // 2
        for dx in range(-stroke, stroke + 1):
            for dy in range(-stroke, stroke + 1):
                if dx or dy:
                    draw.text((x + dx, cy + dy), ln, font=font, fill=(0, 0, 0))
        draw.text((x, cy), ln, font=font, fill=fill)
        cy += th + 8
    return img


def _wrap_lines(text: str, font, draw, max_width: int) -> list[str]:
    if not text:
        return [""]
    lines: list[str] = []
    for para in text.split("\n"):
        if not para.strip():
            continue
        buf = ""
        for ch in para:
            test = buf + ch
            w = draw.textbbox((0, 0), test, font=font)[2]
            if w > max_width and buf:
                lines.append(buf)
                buf = ch
            else:
                buf = test
        if buf:
            lines.append(buf)
    return lines or [text]


def resolve_episode_voiceover() -> tuple[Path | None, bool]:
    wav = OUT_DIR / "voiceover.wav"
    if wav.is_file() and wav.stat().st_size > 1024:
        return wav, True
    return None, False


def write_voiceover_script() -> Path:
    path = OUT_DIR / "voiceover_script.txt"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(VOICEOVER_SCRIPT.strip() + "\n", encoding="utf-8")
    return path


def _srt_time(seconds: float) -> str:
    h = int(seconds // 3600)
    m = int((seconds % 3600) // 60)
    s = int(seconds % 60)
    ms = int((seconds % 1) * 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def _wrap_subtitle(text: str, max_len: int = 16) -> str:
    if len(text) <= max_len:
        return text
    parts = re.split(r"([，,。！？；;：:\n])", text)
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


def generate_subtitles_srt(path: Path, total_duration: float = 50.0) -> None:
    """Timing from voiceover_script lines (vo starts ~2s)."""
    lines = [ln.strip() for ln in VOICEOVER_SCRIPT.splitlines() if ln.strip()]
    vo_start, vo_end = 2.0, min(49.0, total_duration - 0.5)
    chunk = (vo_end - vo_start) / max(len(lines), 1)
    entries: list[tuple[float, float, str]] = []
    for i, text in enumerate(lines):
        start = vo_start + i * chunk
        end = min(vo_start + (i + 1) * chunk - 0.05, vo_end)
        entries.append((start, end, _wrap_subtitle(text)))
    blocks = [
        f"{idx}\n{_srt_time(s)} --> {_srt_time(e)}\n{t}\n"
        for idx, (s, e, t) in enumerate(entries, start=1)
    ]
    path.write_text("\n".join(blocks), encoding="utf-8")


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
    r = subprocess.run(cmd, capture_output=True, text=True, check=False)
    try:
        return float(r.stdout.strip())
    except ValueError:
        return 0.0


def concat_clips(clips: list[Path], output: Path) -> None:
    ffmpeg = require_ffmpeg()
    output.parent.mkdir(parents=True, exist_ok=True)
    lst = output.parent / "_concat_ep02.txt"
    lines = [f"file '{c.resolve()}'" for c in clips if c.is_file()]
    if not lines:
        raise RuntimeError("No clips to concat")
    lst.write_text("\n".join(lines) + "\n", encoding="utf-8")
    subprocess.run(
        [
            ffmpeg,
            "-y",
            "-f",
            "concat",
            "-safe",
            "0",
            "-i",
            str(lst),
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
    lst.unlink(missing_ok=True)
