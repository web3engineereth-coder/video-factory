#!/usr/bin/env python3
"""Episode 02 v2: faster 30-38s publish with comment hook, voiceover, BGM."""

from __future__ import annotations

import json
import shutil
import subprocess
from datetime import datetime, timezone
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageEnhance

from compare_episode_02_common import (
    OUT_DIR,
    PROJECT_ROOT,
    TARGET_H,
    TARGET_W,
    draw_text_center,
    probe_duration,
    require_ffmpeg,
    subtitle_font,
)
from pipeline_common import ensure_bgm, write_json
from run_compare_episode_02 import compose_vertical_frame

VOICEOVER_SCRIPT_SHORT = """上一条评论区很多人说：

网上有数据集，
自己训练不就行了吗？

我真去训练了一版。

结果很尴尬。

我自己训练出来的 player 模型，
第一版还不如原版目标检测模型稳。

为什么？

因为原版模型，
本来就很会识别人。

而我这个模型，
只看过一千多张三角洲截图。

数据少。
场景少。
负样本也不够。

更关键的是：

player，
不等于敌人。

它能识别角色，
不代表它知道谁是敌人。

所以自己训练，
不是一定更强。

AI 识别敌人，
最难的不是看见人。

而是知道：
谁该打。"""

OUT_FPS = 24.0
CLIP_START_SEC = 48.0  # high-action window in video_01

TIMELINE = [
    {"id": "comment", "out_sec": 1.5, "speed": 1.0, "overlay": "评论区都说：\n自己训练不就行了？"},
    {"id": "default", "out_sec": 4.0, "speed": 1.25, "source": "default", "overlay": "原版 YOLO 反而更稳"},
    {"id": "player", "out_sec": 4.0, "speed": 1.25, "source": "player", "overlay": "我训练的第一版翻车了"},
    {"id": "side_a", "out_sec": 8.0, "speed": 1.35, "source": "side", "overlay": "同一段视频，对比很明显"},
    {"id": "shots", "out_sec": 6.0, "speed": 1.0, "source": "shots", "overlay": "数据少，负样本不够"},
    {"id": "player_info", "out_sec": 6.0, "speed": 1.0, "source": "info", "overlay": "player 不等于 enemy"},
    {"id": "side_b", "out_sec": 6.0, "speed": 1.35, "source": "side", "overlay": "AI 识别敌人，难的不是看见人\n而是知道谁该打"},
]


def resolve_voiceover() -> tuple[Path | None, str | None]:
    for p in (OUT_DIR / "voiceover.wav", PROJECT_ROOT / "output" / "voiceover.wav"):
        if p.is_file() and p.stat().st_size > 1024:
            return p.resolve(), str(p.relative_to(PROJECT_ROOT))
    return None, None


def write_short_script() -> Path:
    path = OUT_DIR / "voiceover_script_short.txt"
    path.write_text(VOICEOVER_SCRIPT_SHORT.strip() + "\n", encoding="utf-8")
    return path


def generate_short_subtitles(path: Path, total_duration: float) -> None:
    lines = [ln.strip() for ln in VOICEOVER_SCRIPT_SHORT.splitlines() if ln.strip()]
    vo_start, vo_end = 0.5, total_duration - 0.3
    chunk = (vo_end - vo_start) / max(len(lines), 1)
    import re

    def wrap(t: str, n: int = 16) -> str:
        if len(t) <= n:
            return t
        parts = re.split(r"([，,。！？；;：:])", t)
        buf, out = "", []
        for part in parts:
            if not part:
                continue
            if len(buf) + len(part) > n and buf:
                out.append(buf)
                buf = part
            else:
                buf += part
        if buf:
            out.append(buf)
        return "\n".join(out[:2])

    def srt_time(s: float) -> str:
        h, m = int(s // 3600), int((s % 3600) // 60)
        sec, ms = int(s % 60), int((s % 1) * 1000)
        return f"{h:02d}:{m:02d}:{sec:02d},{ms:03d}"

    blocks = []
    for i, text in enumerate(lines):
        start = vo_start + i * chunk
        end = min(vo_start + (i + 1) * chunk - 0.04, vo_end)
        blocks.append(f"{i+1}\n{srt_time(start)} --> {srt_time(end)}\n{wrap(text)}\n")
    path.write_text("\n".join(blocks), encoding="utf-8")


def comment_hook_frames(duration: float, fps: float) -> list[np.ndarray]:
    img_path = OUT_DIR / "comment_screenshot.jpg"
    if not img_path.is_file():
        raise SystemExit(f"Missing comment screenshot: {img_path}")

    base = Image.open(img_path).convert("RGB")
    # cover 1080x1920
    bw, bh = base.size
    scale = max(TARGET_W / bw, TARGET_H / bh) * 1.08
    nw, nh = int(bw * scale), int(bh * scale)
    base = base.resize((nw, nh), Image.Resampling.LANCZOS)
    x0, y0 = (nw - TARGET_W) // 2, (nh - TARGET_H) // 2
    base = base.crop((x0, y0, x0 + TARGET_W, y0 + TARGET_H))
    base = ImageEnhance.Brightness(base).enhance(0.55)

    overlay = Image.new("RGBA", (TARGET_W, TARGET_H), (0, 0, 0, 90))
    base = Image.alpha_composite(base.convert("RGBA"), overlay).convert("RGB")

    n = max(1, int(duration * fps))
    frames = []
    for _ in range(n):
        img = base.copy()
        draw_text_center(img, "评论区都说：", TARGET_H // 2 - 100, font_size=56, max_width=920)
        draw_text_center(
            img,
            "“自己训练不就行了？”",
            TARGET_H // 2 + 20,
            font_size=52,
            fill=(255, 230, 120),
            max_width=920,
        )
        frames.append(cv2.cvtColor(np.asarray(img), cv2.COLOR_RGB2BGR))
    return frames


def _overlay_title(frame_bgr: np.ndarray, text: str, y: int = 160) -> np.ndarray:
    rgb = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2RGB)
    img = Image.fromarray(rgb)
    draw_text_center(img, text, y, font_size=44, max_width=980)
    return cv2.cvtColor(np.asarray(img), cv2.COLOR_RGB2BGR)


def read_video_segment(
    path: Path,
    *,
    start_sec: float,
    out_duration: float,
    speed: float,
    mode: str,
    overlay: str,
) -> list[np.ndarray]:
    """Read source segment; output `out_duration` seconds at OUT_FPS after speed-up."""
    cap = cv2.VideoCapture(str(path))
    if not cap.isOpened():
        raise SystemExit(f"Cannot open {path}")
    src_fps = cap.get(cv2.CAP_PROP_FPS) or OUT_FPS
    src_need = out_duration * speed
    start_frame = int(start_sec * src_fps)
    cap.set(cv2.CAP_PROP_POS_FRAMES, start_frame)

    out_n = int(out_duration * OUT_FPS)
    frames: list[np.ndarray] = []
    max_read = int(src_need * src_fps) + 2
    raw: list[np.ndarray] = []
    while len(raw) < max_read:
        ok, frame = cap.read()
        if not ok:
            break
        raw.append(frame)
    cap.release()

    if not raw:
        return [np.zeros((TARGET_H, TARGET_W, 3), dtype=np.uint8)] * out_n

    pick = np.linspace(0, len(raw) - 1, out_n).astype(int)
    for pi in pick:
        f = raw[pi]
        if mode == "default":
            out = compose_vertical_frame(f, f, left_label="原版 YOLO：person", right_label="")
        elif mode == "player":
            out = compose_vertical_frame(f, f, left_label="", right_label="player_v1：player")
        else:
            out = f if f.shape[1] == TARGET_W else cv2.resize(f, (TARGET_W, TARGET_H))
        frames.append(_overlay_title(out, overlay))
    return frames


def still_slideshow(
    image_paths: list[Path],
    duration: float,
    overlay: str,
    *,
    max_each: float = 2.0,
) -> list[np.ndarray]:
    fps = OUT_FPS
    n_total = int(duration * fps)
    usable = [p for p in image_paths if p.is_file()]
    if not usable:
        img = Image.new("RGB", (TARGET_W, TARGET_H), (20, 20, 24))
        draw_text_center(img, overlay, TARGET_H // 2, font_size=44, max_width=960)
        f = cv2.cvtColor(np.asarray(img), cv2.COLOR_RGB2BGR)
        return [f] * n_total

    per = min(max_each, duration / len(usable))
    per_frames = max(1, int(per * fps))
    frames: list[np.ndarray] = []
    for p in usable:
        im = Image.open(p).convert("RGB")
        bw, bh = im.size
        scale = min(TARGET_W / bw, (TARGET_H - 200) / bh)
        nw, nh = int(bw * scale), int(bh * scale)
        im = im.resize((nw, nh), Image.Resampling.LANCZOS)
        canvas = Image.new("RGB", (TARGET_W, TARGET_H), (16, 16, 20))
        canvas.paste(im, ((TARGET_W - nw) // 2, (TARGET_H - nh) // 2 + 80))
        draw_text_center(canvas, overlay, 120, font_size=42, max_width=960)
        bgr = cv2.cvtColor(np.asarray(canvas), cv2.COLOR_RGB2BGR)
        for _ in range(per_frames):
            frames.append(bgr)
    while len(frames) < n_total and frames:
        frames.append(frames[-1])
    return frames[:n_total]


def collect_info_images() -> list[Path]:
    paths: list[Path] = []
    train_img = PROJECT_ROOT / "datasets" / "images" / "train"
    if train_img.is_dir():
        samples = sorted(train_img.glob("*.jpg"))[:2]
        paths.extend(samples)
    results = PROJECT_ROOT / "runs" / "player" / "player_v1" / "results.png"
    if results.is_file():
        paths.append(results)
    cover = OUT_DIR / "screenshots" / "cover_candidate.jpg"
    if cover.is_file():
        paths.append(cover)
    return paths


def collect_shot_images() -> list[Path]:
    shot_dir = OUT_DIR / "screenshots"
    order = [
        "001_default_better.jpg",
        "002_player_missed.jpg",
        "003_false_positive.jpg",
        "004_best_contrast.jpg",
        "cover_candidate.jpg",
    ]
    return [shot_dir / n for n in order if (shot_dir / n).is_file()]


def write_mp4(frames: list[np.ndarray], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    h, w = frames[0].shape[:2]
    writer = cv2.VideoWriter(
        str(path), cv2.VideoWriter_fourcc(*"mp4v"), OUT_FPS, (w, h)
    )
    for f in frames:
        writer.write(f)
    writer.release()


def burn_subtitles(video: Path, srt: Path, output: Path) -> None:
    from PIL import ImageDraw

    entries: list[tuple[float, float, str]] = []
    if srt.is_file():
        for block in srt.read_text(encoding="utf-8").strip().split("\n\n"):
            lines = block.strip().splitlines()
            if len(lines) < 3:
                continue
            times = lines[1].split(" --> ")

            def parse_ts(ts: str) -> float:
                h, m, rest = ts.strip().split(":")
                s, ms = rest.split(",")
                return int(h) * 3600 + int(m) * 60 + int(s) + int(ms) / 1000

            entries.append((parse_ts(times[0]), parse_ts(times[1]), "\n".join(lines[2:])))

    cap = cv2.VideoCapture(str(video))
    writer = cv2.VideoWriter(
        str(output),
        cv2.VideoWriter_fourcc(*"mp4v"),
        OUT_FPS,
        (TARGET_W, TARGET_H),
    )
    idx = 0
    while True:
        ok, frame = cap.read()
        if not ok:
            break
        t = idx / OUT_FPS
        active = [e for e in entries if e[0] <= t < e[1]]
        if active:
            rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            img = Image.fromarray(rgb)
            draw = ImageDraw.Draw(img)
            font = subtitle_font(34)
            y = TARGET_H - 200
            for _, _, text in active[-1:]:
                for line in text.split("\n"):
                    bbox = draw.textbbox((0, 0), line, font=font)
                    tw = bbox[2] - bbox[0]
                    x = (TARGET_W - tw) // 2
                    for dx in range(-2, 3):
                        for dy in range(-2, 3):
                            draw.text((x + dx, y + dy), line, font=font, fill=(0, 0, 0))
                    draw.text((x, y), line, font=font, fill=(255, 255, 255))
                    y += bbox[3] - bbox[1] + 4
            frame = cv2.cvtColor(np.asarray(img), cv2.COLOR_RGB2BGR)
        writer.write(frame)
        idx += 1
    cap.release()
    writer.release()


def _has_audio(path: Path) -> bool:
    ffprobe = shutil.which("ffprobe")
    if not ffprobe:
        return False
    r = subprocess.run(
        [ffprobe, "-v", "error", "-select_streams", "a", "-show_entries", "stream=codec_type", "-of", "csv=p=0", str(path)],
        capture_output=True,
        text=True,
        check=False,
    )
    return "audio" in r.stdout


def mux_final(
    video: Path,
    output: Path,
    *,
    voiceover: Path | None,
    bgm: Path | None,
    game_volume: float = 0.2,
    bgm_volume: float = 0.17,
    voice_volume: float = 1.0,
) -> None:
    ffmpeg = require_ffmpeg()
    work = OUT_DIR / "_v2_work"
    work.mkdir(parents=True, exist_ok=True)
    mixed = work / "audio.m4a"

    inputs = ["-i", str(video.resolve())]
    filters: list[str] = []
    mix: list[str] = []
    idx = 0

    if voiceover and voiceover.is_file():
        inputs.extend(["-i", str(voiceover.resolve())])
        filters.append(f"[{idx}:a]volume={voice_volume}[voice]")
        mix.append("[voice]")
        idx += 1

    if bgm and bgm.is_file():
        inputs.extend(["-i", str(bgm.resolve())])
        filters.append(f"[{idx}:a]volume={bgm_volume},aloop=loop=-1:size=2e+09[bgm]")
        mix.append("[bgm]")
        idx += 1

    if mix:
        if len(mix) == 1:
            filters.append(f"{mix[0]}aformat=fltp:44100:stereo[outa]")
        else:
            filters.append(
                f"{''.join(mix)}amix=inputs={len(mix)}:duration=first:dropout_transition=2[outa]"
            )
        subprocess.run(
            [ffmpeg, "-y", *inputs, "-filter_complex", ";".join(filters), "-map", "[outa]", "-c:a", "aac", "-b:a", "192k", str(mixed)],
            check=True,
        )

    cmd = [ffmpeg, "-y", "-i", str(video.resolve())]
    if mix and mixed.is_file():
        cmd.extend(["-i", str(mixed), "-map", "0:v:0", "-map", "1:a:0", "-shortest"])
    else:
        cmd.extend(["-map", "0:v:0"])
    cmd.extend(["-c:v", "libx264", "-preset", "fast", "-crf", "20", "-pix_fmt", "yuv420p"])
    if mix and mixed.is_file():
        cmd.extend(["-c:a", "aac", "-b:a", "192k"])
    else:
        cmd.append("-an")
    cmd.append(str(output.resolve()))
    subprocess.run(cmd, check=True)


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    problems: list[str] = []

    comment_path = OUT_DIR / "comment_screenshot.jpg"
    default_mp4 = OUT_DIR / "default_yolo.mp4"
    player_mp4 = OUT_DIR / "player_v1.mp4"
    side_mp4 = OUT_DIR / "side_by_side_compare.mp4"

    print("=== Episode 02 v2 素材检查 ===")
    print(f"comment_screenshot.jpg: {'有' if comment_path.is_file() else '无 — 请放入'}")
    vo, vo_rel = resolve_voiceover()
    print(f"voiceover.wav: {'有 → ' + str(vo) if vo else '无 (compare_episode_02/ 或 output/)'}")
    bgm_path, bgm_copied, _ = ensure_bgm()
    print(f"bgm.mp3: {'有 → ' + str(bgm_path) if bgm_path else '无'}")
    side_dur = probe_duration(side_mp4) if side_mp4.is_file() else 0
    print(f"side_by_side_compare.mp4 时长: {side_dur:.1f}s")
    print(f"输出: {OUT_DIR / 'publish_episode_02_v2.mp4'}\n")

    for p in (default_mp4, player_mp4, side_mp4):
        if not p.is_file():
            raise SystemExit(f"Missing required video: {p}")
    if not comment_path.is_file():
        raise SystemExit("请放入 output/compare_episode_02/comment_screenshot.jpg")

    write_short_script()
    total_out = sum(t["out_sec"] for t in TIMELINE)
    srt_path = OUT_DIR / "subtitles_short.srt"
    generate_short_subtitles(srt_path, total_out)

    all_frames: list[np.ndarray] = []
    seg_start = CLIP_START_SEC

    for seg in TIMELINE:
        sid = seg["id"]
        out_sec = seg["out_sec"]
        overlay = seg["overlay"]
        speed = seg.get("speed", 1.25)

        if sid == "comment":
            all_frames.extend(comment_hook_frames(out_sec, OUT_FPS))
        elif seg.get("source") == "default":
            all_frames.extend(
                read_video_segment(
                    default_mp4,
                    start_sec=seg_start,
                    out_duration=out_sec,
                    speed=speed,
                    mode="default",
                    overlay=overlay,
                )
            )
            seg_start += out_sec * speed
        elif seg.get("source") == "player":
            all_frames.extend(
                read_video_segment(
                    player_mp4,
                    start_sec=seg_start,
                    out_duration=out_sec,
                    speed=speed,
                    mode="player",
                    overlay=overlay,
                )
            )
            seg_start += out_sec * speed
        elif seg.get("source") == "side":
            all_frames.extend(
                read_video_segment(
                    side_mp4,
                    start_sec=seg_start,
                    out_duration=out_sec,
                    speed=speed,
                    mode="side",
                    overlay=overlay,
                )
            )
            seg_start += out_sec * speed
        elif seg.get("source") == "shots":
            all_frames.extend(
                still_slideshow(collect_shot_images(), out_sec, overlay, max_each=1.4)
            )
        elif seg.get("source") == "info":
            imgs = collect_info_images()
            # training chart max ~1s
            all_frames.extend(
                still_slideshow(imgs, out_sec, overlay, max_each=1.0 if len(imgs) > 2 else 2.0)
            )

    merged = OUT_DIR / "_publish_v2_nosub.mp4"
    write_mp4(all_frames, merged)
    subbed = OUT_DIR / "_publish_v2_subbed.mp4"
    burn_subtitles(merged, srt_path, subbed)

    final = OUT_DIR / "publish_episode_02_v2.mp4"
    if not vo:
        problems.append("voiceover_missing=true")
    if not bgm_path:
        problems.append("bgm_missing=true")

    mux_final(subbed, final, voiceover=vo, bgm=bgm_path)

    dur = probe_duration(final)
    report = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "duration_target": "30-38s",
        "duration_actual_sec": round(dur, 2),
        "voiceover_used": bool(vo),
        "voiceover_path": vo_rel,
        "comment_screenshot_used": comment_path.is_file(),
        "comment_screenshot_path": "output/compare_episode_02/comment_screenshot.jpg",
        "bgm_used": bool(bgm_path),
        "bgm_path": str(bgm_path) if bgm_path else None,
        "bgm_copied_from_assets": bgm_copied,
        "subtitles_used": True,
        "subtitles_path": "output/compare_episode_02/subtitles_short.srt",
        "speed_used": "1.25x-1.35x",
        "timeline_sec": total_out,
        "final_output": "output/compare_episode_02/publish_episode_02_v2.mp4",
        "problems": problems,
    }
    write_json(OUT_DIR / "episode_02_v2_report.json", report)

    print("=== v2 完成 ===")
    print(f"成片: {final} ({dur:.1f}s)")
    print(f"口播: {'已混入' if vo else '缺失'} | BGM: {'已混入' if bgm_path else '缺失'}")
    print(f"报告: {OUT_DIR / 'episode_02_v2_report.json'}")


if __name__ == "__main__":
    main()
