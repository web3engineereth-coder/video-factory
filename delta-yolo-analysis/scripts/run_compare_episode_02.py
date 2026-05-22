#!/usr/bin/env python3
"""Episode 02: default YOLO vs player_v1 — compare, screenshots, publish."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

import cv2
import numpy as np
from tqdm import tqdm
from ultralytics import YOLO

from compare_episode_02_common import (
    COCO_PERSON,
    CONF,
    DEFAULT_WEIGHTS,
    OUT_DIR,
    TARGET_H,
    TARGET_W,
    VOICEOVER_SCRIPT,
    concat_clips,
    draw_text_center,
    generate_subtitles_srt,
    probe_duration,
    require_ffmpeg,
    resolve_episode_voiceover,
    resolve_input_video,
    resolve_player_weights,
    subtitle_font,
    write_voiceover_script,
)
from dataset_paths import PROJECT_ROOT
from device_utils import device_label, resolve_device
from pipeline_common import ensure_bgm, write_json

import subprocess
import shutil


@dataclass
class FrameBoxes:
    default: list[tuple[float, float, float, float, float]] = field(default_factory=list)
    player: list[tuple[float, float, float, float, float]] = field(default_factory=list)


def run_inference_pair(
    input_video: Path,
    device: str,
) -> tuple[list[np.ndarray], list[np.ndarray], list[FrameBoxes], float, int, tuple[int, int]]:
    """Return annotated frames + box lists; same frame count for both models."""
    default_w = DEFAULT_WEIGHTS.resolve()
    player_w = resolve_player_weights()
    if not default_w.is_file():
        raise SystemExit(f"Default weights missing: {default_w}")

    cap = cv2.VideoCapture(str(input_video))
    if not cap.isOpened():
        raise SystemExit(f"Cannot open video: {input_video}")
    fps = cap.get(cv2.CAP_PROP_FPS) or 24.0
    w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    n = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))

    model_d = YOLO(str(default_w))
    model_p = YOLO(str(player_w))
    dev = resolve_device(device)

    default_frames: list[np.ndarray] = []
    player_frames: list[np.ndarray] = []
    boxes_per_frame: list[FrameBoxes] = []

    idx = 0
    pbar = tqdm(total=n or None, desc="dual-inference")
    while True:
        ok, frame = cap.read()
        if not ok:
            break
        rd = model_d.predict(frame, conf=CONF, device=dev, verbose=False)[0]
        rp = model_p.predict(frame, conf=CONF, device=dev, verbose=False)[0]

        fb = FrameBoxes()
        if rd.boxes is not None and len(rd.boxes):
            for b in rd.boxes:
                cls = int(b.cls.item())
                if cls != COCO_PERSON:
                    continue
                xyxy = b.xyxy[0].tolist()
                conf_v = float(b.conf.item())
                fb.default.append((*xyxy, conf_v))
        if rp.boxes is not None and len(rp.boxes):
            for b in rp.boxes:
                xyxy = b.xyxy[0].tolist()
                conf_v = float(b.conf.item())
                fb.player.append((*xyxy, conf_v))

        ann_d = rd.plot()
        ann_p = rp.plot()
        default_frames.append(ann_d)
        player_frames.append(ann_p)
        boxes_per_frame.append(fb)
        idx += 1
        pbar.update(1)
    pbar.close()
    cap.release()

    if len(default_frames) != len(player_frames):
        raise RuntimeError("Frame count mismatch between models")
    return default_frames, player_frames, boxes_per_frame, fps, w, h


def write_mp4(frames: list[np.ndarray], path: Path, fps: float) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if not frames:
        raise RuntimeError("No frames to write")
    h, w = frames[0].shape[:2]
    fourcc = cv2.VideoWriter_fourcc(*"mp4v")
    writer = cv2.VideoWriter(str(path), fourcc, fps, (w, h))
    for f in frames:
        writer.write(f)
    writer.release()


def _fit_panel(frame: np.ndarray, pw: int, ph: int) -> np.ndarray:
    fh, fw = frame.shape[:2]
    scale = min(pw / fw, ph / fh)
    nw, nh = int(fw * scale), int(fh * scale)
    resized = cv2.resize(frame, (nw, nh), interpolation=cv2.INTER_AREA)
    panel = np.zeros((ph, pw, 3), dtype=np.uint8)
    x0 = (pw - nw) // 2
    y0 = (ph - nh) // 2
    panel[y0 : y0 + nh, x0 : x0 + nw] = resized
    return panel


def compose_vertical_frame(
    default_bgr: np.ndarray,
    player_bgr: np.ndarray,
    *,
    main_title: str = "原版 YOLO vs 自训练 player_v1",
    left_label: str = "原版 YOLO：person",
    right_label: str = "player_v1：player",
    bottom: str = "自己训练，不一定更强",
    bg_blur: np.ndarray | None = None,
) -> np.ndarray:
    from PIL import Image, ImageDraw

    W, H = TARGET_W, TARGET_H
    canvas = np.zeros((H, W, 3), dtype=np.uint8)
    if bg_blur is not None:
        bg = cv2.resize(bg_blur, (W, H))
        bg = cv2.GaussianBlur(bg, (51, 51), 0)
        canvas = (bg * 0.35).astype(np.uint8)
    else:
        blend = cv2.addWeighted(default_bgr, 0.5, player_bgr, 0.5, 0)
        canvas = cv2.resize(blend, (W, H))
        canvas = cv2.GaussianBlur(canvas, (51, 51), 0)

    top_h = 130
    panel_y = top_h + 50
    panel_h = H - panel_y - 140
    panel_w = (W - 60) // 2
    left_x, right_x = 30, 30 + panel_w + 20

    lp = _fit_panel(default_bgr, panel_w, panel_h)
    rp = _fit_panel(player_bgr, panel_w, panel_h)
    canvas[panel_y : panel_y + panel_h, left_x : left_x + panel_w] = lp
    canvas[panel_y : panel_y + panel_h, right_x : right_x + panel_w] = rp

    rgb = cv2.cvtColor(canvas, cv2.COLOR_BGR2RGB)
    img = Image.fromarray(rgb)
    draw = ImageDraw.Draw(img)
    font_title = subtitle_font(44)
    font_sub = subtitle_font(30)
    font_bottom = subtitle_font(40)

    def center_text(text, y, font, fill=(255, 255, 255)):
        bbox = draw.textbbox((0, 0), text, font=font)
        tw = bbox[2] - bbox[0]
        x = (W - tw) // 2
        for dx, dy in [(-2, 0), (2, 0), (0, -2), (0, 2)]:
            draw.text((x + dx, y + dy), text, font=font, fill=(0, 0, 0))
        draw.text((x, y), text, font=font, fill=fill)

    center_text(main_title, 36, font_title)
    draw.text((left_x + 8, top_h + 8), left_label, font=font_sub, fill=(200, 220, 255))
    draw.text((right_x + 8, top_h + 8), right_label, font=font_sub, fill=(255, 210, 180))
    center_text(bottom, H - 100, font_bottom, fill=(255, 230, 120))

    return cv2.cvtColor(np.asarray(img), cv2.COLOR_RGB2BGR)


def build_side_by_side(
    default_frames: list[np.ndarray],
    player_frames: list[np.ndarray],
    fps: float,
    output: Path,
) -> None:
    frames_out = []
    for d, p in tqdm(zip(default_frames, player_frames), total=len(default_frames), desc="side-by-side"):
        bg = cv2.addWeighted(d, 0.5, p, 0.5, 0)
        frames_out.append(compose_vertical_frame(d, p, bg_blur=bg))
    write_mp4(frames_out, output, fps)


def iou(a: tuple, b: tuple) -> float:
    ax1, ay1, ax2, ay2 = a[:4]
    bx1, by1, bx2, by2 = b[:4]
    ix1, iy1 = max(ax1, bx1), max(ay1, by1)
    ix2, iy2 = min(ax2, bx2), min(ay2, by2)
    if ix2 <= ix1 or iy2 <= iy1:
        return 0.0
    inter = (ix2 - ix1) * (iy2 - iy1)
    area_a = (ax2 - ax1) * (ay2 - ay1)
    area_b = (bx2 - bx1) * (by2 - by1)
    union = area_a + area_b - inter
    return inter / union if union > 0 else 0.0


def score_frames(boxes_per_frame: list[FrameBoxes]) -> dict[str, list[tuple[int, float]]]:
    missed: list[tuple[int, float]] = []
    false_pos: list[tuple[int, float]] = []
    count_diff: list[tuple[int, float]] = []
    contrast: list[tuple[int, float]] = []

    for i, fb in enumerate(boxes_per_frame):
        nd, np_ = len(fb.default), len(fb.player)
        diff_count = abs(nd - np_)

        matched_p = set()
        unmatched_d = 0
        for db in fb.default:
            best_iou = 0.0
            best_j = -1
            for j, pb in enumerate(fb.player):
                if j in matched_p:
                    continue
                v = iou(db, pb)
                if v > best_iou:
                    best_iou, best_j = v, j
            if best_iou < 0.3:
                unmatched_d += 1
            elif best_j >= 0:
                matched_p.add(best_j)

        extra_p = max(0, np_ - len(matched_p))

        if nd > 0 and np_ == 0:
            missed.append((i, nd * 2.0 + 5))
        elif unmatched_d > 0:
            missed.append((i, unmatched_d * 3.0 + diff_count))

        if np_ > 0 and nd == 0:
            false_pos.append((i, np_ * 2.5 + 5))
        elif extra_p > 0 and nd == 0:
            false_pos.append((i, extra_p * 3.0))
        elif extra_p > 0:
            false_pos.append((i, extra_p * 2.0))

        if diff_count >= 2:
            count_diff.append((i, diff_count * 2.0 + unmatched_d + extra_p))

        contrast.append((i, diff_count * 2 + unmatched_d * 4 + extra_p * 3 + (nd > 0) * (np_ == 0) * 10))

    for key in ("missed", "false_pos", "count_diff", "contrast"):
        locals()[key].sort(key=lambda x: -x[1])

    return {
        "missed": sorted(missed, key=lambda x: -x[1]),
        "false_pos": sorted(false_pos, key=lambda x: -x[1]),
        "count_diff": sorted(count_diff, key=lambda x: -x[1]),
        "contrast": sorted(contrast, key=lambda x: -x[1]),
    }


def screenshot_compare(
    idx: int,
    default_bgr: np.ndarray,
    player_bgr: np.ndarray,
    tag: str,
    extra_red: str,
    path: Path,
) -> None:
    from PIL import Image, ImageDraw

    comp = compose_vertical_frame(default_bgr, player_bgr)
    rgb = cv2.cvtColor(comp, cv2.COLOR_BGR2RGB)
    img = Image.fromarray(rgb)
    draw = ImageDraw.Draw(img)
    font = subtitle_font(34)
    draw.text((40, TARGET_H - 200), "左：原版 YOLO", font=font, fill=(220, 220, 255))
    draw.text((TARGET_W // 2 + 20, TARGET_H - 200), "右：自训练 player_v1", font=font, fill=(255, 210, 180))
    if extra_red:
        rf = subtitle_font(38)
        bbox = draw.textbbox((0, 0), extra_red, font=rf)
        tw = bbox[2] - bbox[0]
        x = (TARGET_W - tw) // 2
        for dx in range(-2, 3):
            for dy in range(-2, 3):
                draw.text((x + dx, 260 + dy), extra_red, font=rf, fill=(0, 0, 0))
        draw.text((x, 260), extra_red, font=rf, fill=(255, 40, 40))
    path.parent.mkdir(parents=True, exist_ok=True)
    cv2.imwrite(str(path), cv2.cvtColor(np.asarray(img), cv2.COLOR_RGB2BGR), [cv2.IMWRITE_JPEG_QUALITY, 92])


def export_screenshots(
    scores: dict,
    default_frames: list[np.ndarray],
    player_frames: list[np.ndarray],
    shot_dir: Path,
) -> list[str]:
    saved: list[str] = []

    def pick(lst: list[tuple[int, float]], n: int) -> list[int]:
        seen: set[int] = set()
        out: list[int] = []
        for i, _ in lst:
            if i in seen:
                continue
            seen.add(i)
            out.append(i)
            if len(out) >= n:
                break
        return out

    missed_idxs = pick(scores["missed"], 3)
    fp_idxs = pick(scores["false_pos"], 3)
    cd_idxs = pick(scores["count_diff"], 2)
    cover_idx = scores["contrast"][0][0] if scores["contrast"] else 0

    for j, i in enumerate(missed_idxs):
        p = shot_dir / f"player_missed_{j+1:03d}.jpg"
        screenshot_compare(i, default_frames[i], player_frames[i], "missed", "自训练漏了", p)
        saved.append(str(p.relative_to(PROJECT_ROOT)))

    for j, i in enumerate(fp_idxs):
        p = shot_dir / f"false_positive_{j+1:03d}.jpg"
        screenshot_compare(i, default_frames[i], player_frames[i], "fp", "自训练误判", p)
        saved.append(str(p.relative_to(PROJECT_ROOT)))

    for j, i in enumerate(cd_idxs):
        p = shot_dir / f"count_diff_{j+1:03d}.jpg"
        screenshot_compare(i, default_frames[i], player_frames[i], "cd", "", p)
        saved.append(str(p.relative_to(PROJECT_ROOT)))

    cover = shot_dir / "cover_candidate.jpg"
    screenshot_compare(cover_idx, default_frames[cover_idx], player_frames[cover_idx], "cover", "", cover)
    saved.append(str(cover.relative_to(PROJECT_ROOT)))

    if missed_idxs:
        screenshot_compare(
            missed_idxs[0],
            default_frames[missed_idxs[0]],
            player_frames[missed_idxs[0]],
            "001",
            "原版反而更稳",
            shot_dir / "001_default_better.jpg",
        )
        saved.append("output/compare_episode_02/screenshots/001_default_better.jpg")
    if len(missed_idxs) > 1:
        screenshot_compare(
            missed_idxs[1],
            default_frames[missed_idxs[1]],
            player_frames[missed_idxs[1]],
            "002",
            "自训练漏了",
            shot_dir / "002_player_missed.jpg",
        )
        saved.append("output/compare_episode_02/screenshots/002_player_missed.jpg")
    if fp_idxs:
        screenshot_compare(
            fp_idxs[0],
            default_frames[fp_idxs[0]],
            player_frames[fp_idxs[0]],
            "003",
            "自训练误判",
            shot_dir / "003_false_positive.jpg",
        )
        saved.append("output/compare_episode_02/screenshots/003_false_positive.jpg")
    screenshot_compare(
        cover_idx,
        default_frames[cover_idx],
        player_frames[cover_idx],
        "004",
        "",
        shot_dir / "004_best_contrast.jpg",
    )
    saved.append("output/compare_episode_02/screenshots/004_best_contrast.jpg")

    return list(dict.fromkeys(saved))


def _text_slide_frames(
    text: str,
    *,
    duration: float,
    fps: float,
    subtitle: str | None = None,
    bg_frame: np.ndarray | None = None,
) -> list[np.ndarray]:
    from PIL import Image

    n = max(1, int(duration * fps))
    frames = []
    for _ in range(n):
        if bg_frame is not None:
            canvas = compose_vertical_frame(bg_frame, bg_frame)
        else:
            canvas = np.zeros((TARGET_H, TARGET_W, 3), dtype=np.uint8)
        rgb = cv2.cvtColor(canvas, cv2.COLOR_BGR2RGB)
        img = Image.fromarray(rgb)
        draw_text_center(img, text, TARGET_H // 2 - 80, font_size=52, max_width=900)
        if subtitle:
            draw_text_center(img, subtitle, TARGET_H // 2 + 120, font_size=36, fill=(200, 200, 200), max_width=900)
        frames.append(cv2.cvtColor(np.asarray(img), cv2.COLOR_RGB2BGR))
    return frames


def _clip_frames(
    default_frames: list[np.ndarray],
    player_frames: list[np.ndarray],
    start_idx: int,
    n_frames: int,
    overlay: str,
    *,
    mode: str = "side",
) -> list[np.ndarray]:
    from PIL import Image

    end = min(start_idx + n_frames, len(default_frames))
    out = []
    for i in range(start_idx, end):
        if mode == "default":
            base = default_frames[i]
            comp = compose_vertical_frame(base, base, left_label="原版 YOLO：person", right_label="")
        elif mode == "player":
            base = player_frames[i]
            comp = compose_vertical_frame(base, base, left_label="", right_label="player_v1：player")
        else:
            comp = compose_vertical_frame(default_frames[i], player_frames[i])
        rgb = cv2.cvtColor(comp, cv2.COLOR_BGR2RGB)
        img = Image.fromarray(rgb)
        draw_text_center(img, overlay, 180, font_size=46, max_width=960)
        out.append(cv2.cvtColor(np.asarray(img), cv2.COLOR_RGB2BGR))
    return out


def _screenshot_montage(
    shot_dir: Path,
    duration: float,
    fps: float,
    overlay: str,
) -> list[np.ndarray]:
    from PIL import Image

    paths = [
        shot_dir / "001_default_better.jpg",
        shot_dir / "002_player_missed.jpg",
        shot_dir / "003_false_positive.jpg",
        shot_dir / "004_best_contrast.jpg",
        shot_dir / "cover_candidate.jpg",
    ]
    paths = [p for p in paths if p.is_file()]
    if not paths:
        return _text_slide_frames(overlay, duration=duration, fps=fps)

    n = max(1, int(duration * fps))
    per = max(1, n // len(paths))
    frames: list[np.ndarray] = []
    for p in paths:
        im = cv2.imread(str(p))
        if im is None:
            continue
        im = cv2.resize(im, (TARGET_W, TARGET_H))
        for _ in range(per):
            rgb = cv2.cvtColor(im, cv2.COLOR_BGR2RGB)
            img = Image.fromarray(rgb)
            draw_text_center(img, overlay, 120, font_size=44, max_width=960)
            frames.append(cv2.cvtColor(np.asarray(img), cv2.COLOR_RGB2BGR))
    while len(frames) < n and frames:
        frames.append(frames[-1])
    return frames[:n]


def build_publish(
    default_frames: list[np.ndarray],
    player_frames: list[np.ndarray],
    fps: float,
    shot_dir: Path,
    scores: dict,
    merged_nosub: Path,
) -> None:
    best_start = scores["contrast"][0][0] if scores["contrast"] else 0
    seg_fps = fps

    parts: list[list[np.ndarray]] = []
    parts.append(
        _text_slide_frames(
            "评论区都说：自己训练不就行了？",
            duration=2.0,
            fps=seg_fps,
        )
    )
    parts.append(
        _clip_frames(
            default_frames,
            player_frames,
            best_start,
            int(4.0 * seg_fps),
            "原版 YOLO 反而更稳",
            mode="default",
        )
    )
    parts.append(
        _clip_frames(
            default_frames,
            player_frames,
            best_start + int(2 * seg_fps),
            int(6.0 * seg_fps),
            "我训练的第一版翻车了",
            mode="player",
        )
    )
    parts.append(
        _clip_frames(
            default_frames,
            player_frames,
            best_start,
            int(10.0 * seg_fps),
            "同一段视频，同一批画面",
            mode="side",
        )
    )
    parts.append(_screenshot_montage(shot_dir, 10.0, seg_fps, "数据少，负样本不够"))
    parts.append(
        _clip_frames(
            default_frames,
            player_frames,
            best_start + int(5 * seg_fps),
            int(10.0 * seg_fps),
            "player 不等于 enemy",
            mode="side",
        )
    )
    parts.append(
        _text_slide_frames(
            "AI 识别敌人，难的不是看见人\n而是知道谁该打",
            duration=8.0,
            fps=seg_fps,
        )
    )

    all_frames = [f for block in parts for f in block]
    write_mp4(all_frames, merged_nosub, seg_fps)


def burn_subtitles_pillow(video: Path, srt: Path, output: Path) -> None:
    from PIL import Image, ImageDraw

    entries: list[tuple[float, float, str]] = []
    if srt.is_file():
        blocks = srt.read_text(encoding="utf-8").strip().split("\n\n")
        for block in blocks:
            lines = block.strip().splitlines()
            if len(lines) < 3:
                continue
            times = lines[1].split(" --> ")
            if len(times) != 2:
                continue

            def parse_ts(ts: str) -> float:
                h, m, rest = ts.strip().split(":")
                s, ms = rest.split(",")
                return int(h) * 3600 + int(m) * 60 + int(s) + int(ms) / 1000

            start, end = parse_ts(times[0]), parse_ts(times[1])
            text = "\n".join(lines[2:])
            entries.append((start, end, text))

    cap = cv2.VideoCapture(str(video))
    fps = cap.get(cv2.CAP_PROP_FPS) or 24.0
    w, h = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)), int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    fourcc = cv2.VideoWriter_fourcc(*"mp4v")
    output.parent.mkdir(parents=True, exist_ok=True)
    writer = cv2.VideoWriter(str(output), fourcc, fps, (w, h))
    idx = 0
    while True:
        ok, frame = cap.read()
        if not ok:
            break
        t = idx / fps
        active = [e for e in entries if e[0] <= t < e[1]]
        if active:
            rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            img = Image.fromarray(rgb)
            draw = ImageDraw.Draw(img)
            font = subtitle_font(38)
            y = h - 160
            for _, _, text in active[-1:]:
                for line in text.split("\n"):
                    bbox = draw.textbbox((0, 0), line, font=font)
                    tw = bbox[2] - bbox[0]
                    x = (w - tw) // 2
                    for dx in range(-2, 3):
                        for dy in range(-2, 3):
                            draw.text((x + dx, y + dy), line, font=font, fill=(0, 0, 0))
                    draw.text((x, y), line, font=font, fill=(255, 255, 255))
                    y += bbox[3] - bbox[1] + 6
            frame = cv2.cvtColor(np.asarray(img), cv2.COLOR_RGB2BGR)
        writer.write(frame)
        idx += 1
    cap.release()
    writer.release()


def _has_audio(path: Path) -> bool:
    ffprobe = shutil.which("ffprobe")
    if not ffprobe or not path.is_file():
        return False
    r = subprocess.run(
        [ffprobe, "-v", "error", "-select_streams", "a", "-show_entries", "stream=codec_type", "-of", "csv=p=0", str(path)],
        capture_output=True,
        text=True,
        check=False,
    )
    return "audio" in r.stdout


def finalize_episode_publish(
    merged_video: Path,
    output: Path,
    *,
    voiceover: Path | None,
    bgm: Path | None,
    srt: Path,
    game_volume: float = 0.25,
    bgm_volume: float = 0.18,
    voice_volume: float = 1.0,
) -> None:
    ffmpeg = require_ffmpeg()
    work = output.parent / "_publish_work"
    work.mkdir(parents=True, exist_ok=True)
    subbed = work / "video_subbed.mp4"
    burn_subtitles_pillow(merged_video, srt, subbed)

    mixed_audio = work / "publish_audio.m4a"
    inputs = ["-i", str(subbed.resolve())]
    filters: list[str] = []
    mix: list[str] = []
    idx = 0

    if _has_audio(subbed):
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

    if mix:
        if len(mix) == 1:
            filters.append(f"{mix[0]}aformat=fltp:44100:stereo[outa]")
        else:
            filters.append(
                f"{''.join(mix)}amix=inputs={len(mix)}:duration=first:dropout_transition=2[outa]"
            )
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

    cmd = [ffmpeg, "-y", "-i", str(subbed.resolve())]
    if mix and mixed_audio.is_file():
        cmd.extend(["-i", str(mixed_audio.resolve()), "-map", "0:v:0", "-map", "1:a:0", "-shortest"])
    else:
        cmd.extend(["-map", "0:v:0", "-an"])
    cmd.extend(["-c:v", "libx264", "-preset", "fast", "-crf", "20", "-pix_fmt", "yuv420p"])
    if mix and mixed_audio.is_file():
        cmd.extend(["-c:a", "aac", "-b:a", "192k"])
    cmd.append(str(output.resolve()))
    subprocess.run(cmd, check=True)


def main() -> None:
    import argparse

    parser = argparse.ArgumentParser(description="Episode 02 compare + publish")
    parser.add_argument("--device", default="mps")
    parser.add_argument("--skip-inference", action="store_true", help="Reuse existing mp4 in OUT_DIR")
    args = parser.parse_args()

    input_video, input_rel = resolve_input_video()
    print(f"Input: {input_rel} ({input_video})")

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    default_out = OUT_DIR / "default_yolo.mp4"
    player_out = OUT_DIR / "player_v1.mp4"
    side_out = OUT_DIR / "side_by_side_compare.mp4"
    publish_out = OUT_DIR / "publish_episode_02.mp4"
    shot_dir = OUT_DIR / "screenshots"
    report_path = OUT_DIR / "compare_report.json"
    problems: list[str] = []

    if args.skip_inference and default_out.is_file() and player_out.is_file():
        cap = cv2.VideoCapture(str(default_out))
        fps = cap.get(cv2.CAP_PROP_FPS) or 24.0
        n = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
        cap.release()
        default_frames, player_frames, boxes_per_frame = [], [], []
        for path in (default_out, player_out):
            c = cv2.VideoCapture(str(path))
            frames = []
            while True:
                ok, f = c.read()
                if not ok:
                    break
                frames.append(f)
            c.release()
            if not path.samefile(default_out):
                player_frames = frames
            else:
                default_frames = frames
        print("Skipped inference; loaded existing annotated videos.")
    else:
        print(f"Device: {device_label(resolve_device(args.device))}")
        default_frames, player_frames, boxes_per_frame, fps, vw, vh = run_inference_pair(
            input_video, args.device
        )
        print(f"Frames: {len(default_frames)} @ {fps:.2f} fps ({vw}x{vh})")
        write_mp4(default_frames, default_out, fps)
        write_mp4(player_frames, player_out, fps)

    if not side_out.is_file() or not args.skip_inference:
        build_side_by_side(default_frames, player_frames, fps, side_out)

    scores = score_frames(boxes_per_frame) if boxes_per_frame else {"missed": [], "false_pos": [], "count_diff": [], "contrast": []}
    if not boxes_per_frame:
        problems.append("diff_scores_skipped: re-run without --skip-inference for screenshots")

    screenshots: list[str] = []
    if boxes_per_frame:
        screenshots = export_screenshots(scores, default_frames, player_frames, shot_dir)

    write_voiceover_script()
    srt_path = OUT_DIR / "subtitles.srt"
    pub_dur = 50.0
    generate_subtitles_srt(srt_path, pub_dur)

    merged_nosub = OUT_DIR / "_publish_merged_nosub.mp4"
    if boxes_per_frame:
        build_publish(default_frames, player_frames, fps, shot_dir, scores, merged_nosub)
    elif side_out.is_file():
        # fallback: use side-by-side trimmed
        cap = cv2.VideoCapture(str(side_out))
        frames = []
        max_f = int(50 * fps)
        while len(frames) < max_f:
            ok, f = cap.read()
            if not ok:
                break
            frames.append(f)
        cap.release()
        write_mp4(frames, merged_nosub, fps)
        problems.append("publish_timeline_simplified: no box data")

    voice_path, voice_used = resolve_episode_voiceover()
    if not voice_used:
        problems.append("voiceover_missing: only voiceover_script.txt; no TTS")

    bgm_path, bgm_copied, _ = ensure_bgm()
    bgm_used = bool(bgm_path)
    if not bgm_used:
        problems.append("bgm_missing=true")

    finalize_episode_publish(
        merged_nosub,
        publish_out,
        voiceover=voice_path,
        bgm=bgm_path,
        srt=srt_path,
        game_volume=0.25,
        bgm_volume=0.18,
        voice_volume=1.0,
    )

    duration = probe_duration(publish_out)
    publish_ready = publish_out.is_file() and side_out.is_file() and (shot_dir / "cover_candidate.jpg").is_file()

    report = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "input_video": input_rel,
        "default_model": "yolov8n.pt",
        "player_model": "runs/player/player_v1/weights/best.pt",
        "conf": CONF,
        "device": device_label(resolve_device(args.device)),
        "default_video": "output/compare_episode_02/default_yolo.mp4",
        "player_video": "output/compare_episode_02/player_v1.mp4",
        "side_by_side": "output/compare_episode_02/side_by_side_compare.mp4",
        "publish_video": "output/compare_episode_02/publish_episode_02.mp4",
        "voiceover_script": "output/compare_episode_02/voiceover_script.txt",
        "subtitles": "output/compare_episode_02/subtitles.srt",
        "screenshots": screenshots,
        "best_cover": "output/compare_episode_02/screenshots/cover_candidate.jpg",
        "conclusion": "第一版自训练 player_v1 不一定比默认 YOLO 强；player 不等于 enemy。",
        "bgm_used": bgm_used,
        "bgm_missing": not bgm_used,
        "bgm_path": str(bgm_path) if bgm_path else None,
        "bgm_copied_from_assets": bgm_copied,
        "voiceover_used": voice_used,
        "subtitle_used": True,
        "publish_ready": publish_ready,
        "publish_duration_sec": round(duration, 2),
        "frame_count": len(default_frames),
        "fps": fps,
        "problems": problems,
    }
    write_json(report_path, report)

    print("\n=== Episode 02 done ===")
    print(f"side_by_side: {side_out}")
    print(f"publish:      {publish_out} ({duration:.1f}s)")
    print(f"cover:        {shot_dir / 'cover_candidate.jpg'}")
    print(f"report:       {report_path}")
    print(f"BGM: {'yes' if bgm_used else 'no'} | Voice: {'yes' if voice_used else 'script only'}")


if __name__ == "__main__":
    main()
