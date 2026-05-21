#!/usr/bin/env python3
"""Publish pipeline: YOLO -> final_parts -> merge -> BGM/subtitles/voice -> final_publish.mp4.

No voice-lab, no TTS, no mock audio.
"""

from __future__ import annotations

import shutil
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

from pipeline_common import (
    PROJECT_ROOT,
    discover_videos,
    ensure_bgm,
    has_yolo_outputs,
    migrate_legacy_yolo,
    slot_output_dir,
    write_json,
)
from publish_common import (
    SPEED,
    TIMELINE,
    best_window_start,
    concat_clips,
    extract_clip,
    finalize_publish,
    generate_subtitles_srt,
    load_report,
    pick_global_best_start,
    probe_duration,
    probe_fps,
    resolve_voiceover_only_local,
    uniform_window_start,
    write_formal_script,
)

SCRIPTS = Path(__file__).resolve().parent
WORK = PROJECT_ROOT / "output" / "_publish_work"


def run_yolo(slot: str, input_video: Path, out_dir: Path) -> None:
    cmd = [
        sys.executable,
        str(SCRIPTS / "analyze_video.py"),
        "--input",
        str(input_video),
        "--output",
        str(out_dir / "annotated.mp4"),
        "--report",
        str(out_dir / "report.json"),
        "--model",
        "yolov8n.pt",
        "--conf",
        "0.35",
        "--device",
        "mps",
    ]
    print(">>", " ".join(cmd))
    subprocess.run(cmd, cwd=PROJECT_ROOT, check=True)


def build_final_part(slot: str, assets: dict) -> Path:
    report = assets[slot]["report"]
    out = slot_output_dir(slot) / "final_part.mp4"
    source_seconds = 15.0 * SPEED
    counts = report.get("per_frame_detection_counts") or []
    fps = probe_fps(report)
    start = best_window_start(counts, fps, source_seconds, min_det=1)
    if sum(counts[int(start * fps) : int(start * fps) + int(source_seconds * fps)]) <= 0:
        start = uniform_window_start(report, source_seconds, 0)
    extract_clip(
        annotated=assets[slot]["annotated"],
        original=assets[slot]["original"],
        start=start,
        source_duration=source_seconds,
        speed=SPEED,
        output=out,
    )
    return out


def build_cross_clips(slots: list[str], assets: dict, work: Path) -> list[Path]:
    clips: list[Path] = []
    per_source = 2.0 * SPEED
    for i in range(5):
        slot = slots[i % len(slots)]
        report = assets[slot]["report"]
        counts = report.get("per_frame_detection_counts") or []
        fps = probe_fps(report)
        start = best_window_start(counts, fps, per_source * 2, min_det=0)
        if start == 0 and not counts:
            start = uniform_window_start(report, per_source, i)
        out = work / f"cross_{i:02d}.mp4"
        extract_clip(
            annotated=assets[slot]["annotated"],
            original=assets[slot]["original"],
            start=start + i * per_source * 0.4,
            source_duration=per_source,
            speed=SPEED,
            output=out,
        )
        clips.append(out)
    return clips


def build_mix_clips(slots: list[str], assets: dict, work: Path) -> list[Path]:
    clips: list[Path] = []
    source_each = 5.0 * SPEED
    for idx, slot in enumerate(slots):
        report = assets[slot]["report"]
        counts = report.get("per_frame_detection_counts") or []
        fps = probe_fps(report)
        start = best_window_start(counts, fps, source_each * 2, min_det=0)
        start += source_each * idx * 0.5
        out = work / f"conclude_{slot}.mp4"
        extract_clip(
            annotated=assets[slot]["annotated"],
            original=assets[slot]["original"],
            start=start,
            source_duration=source_each,
            speed=SPEED,
            output=out,
        )
        clips.append(out)
    return clips


def build_timeline(slots: list[str], assets: dict, work: Path) -> list[Path]:
    reports = {s: assets[s]["report"] for s in slots}
    clips: list[Path] = []
    for step in TIMELINE:
        seg = step["id"]
        out_dur = step["duration"]
        speed = step["speed"]
        src_sec = out_dur * speed
        zoom = step.get("zoom", 1.0)
        key = step["source"]

        if key == "best":
            slot, start = pick_global_best_start(reports, src_sec)
            out = work / f"{seg}.mp4"
            extract_clip(
                annotated=assets[slot]["annotated"],
                original=assets[slot]["original"],
                start=start,
                source_duration=src_sec,
                speed=speed,
                output=out,
                zoom=zoom,
            )
            clips.append(out)
        elif key in assets:
            report = assets[key]["report"]
            counts = report.get("per_frame_detection_counts") or []
            fps = probe_fps(report)
            start = best_window_start(counts, fps, src_sec, min_det=0)
            out = work / f"{seg}.mp4"
            extract_clip(
                annotated=assets[key]["annotated"],
                original=assets[key]["original"],
                start=start,
                source_duration=src_sec,
                speed=speed,
                output=out,
            )
            clips.append(out)
        elif key == "cross":
            clips.extend(build_cross_clips(slots, assets, work))
        elif key == "mix":
            clips.extend(build_mix_clips(slots, assets, work))
    return clips


def print_preflight(videos: list[tuple[str, Path]]) -> dict:
    print("\n========== 执行前扫描 ==========")
    print(f"1. 输入视频数量: {len(videos)}")
    info: dict = {"videos": [], "bgm": None, "voiceover": None}

    for i, (slot, path) in enumerate(videos, start=1):
        out_dir = slot_output_dir(slot)
        migrate_legacy_yolo(slot, path, out_dir)
        ann = out_dir / "annotated.mp4"
        has_ann = has_yolo_outputs(out_dir)
        need_yolo = not has_ann
        print(f"   [{i}] {slot}: {path.name}")
        print(f"       路径: {path}")
        print(f"       annotated.mp4: {'已有' if has_ann else '缺失'}")
        print(f"       需补跑 YOLO: {'是' if need_yolo else '否'}")
        info["videos"].append(
            {
                "slot": slot,
                "path": str(path),
                "annotated": str(ann),
                "has_annotated": has_ann,
                "needs_yolo": need_yolo,
            }
        )

    bgm_path, copied, bgm_src = ensure_bgm()
    if bgm_path:
        print(f"5. BGM: 找到 -> {bgm_path}" + (f" (从 {bgm_src} 复制)" if copied else ""))
    else:
        print("5. BGM: 未找到 (bgm/bgm.mp3 与 ../assets/bgm/ 均无音乐文件)")
    info["bgm"] = str(bgm_path) if bgm_path else None

    vo, vo_missing = resolve_voiceover_only_local()
    if vo:
        print(f"6. 口播: 找到 -> {vo} ({probe_duration(vo):.1f}s)")
    else:
        print("6. 口播: 未找到 output/voiceover.wav (将生成无口播版，字幕用正式文案)")
    info["voiceover"] = str(vo) if vo else None
    info["voiceover_missing"] = vo_missing

    final_out = PROJECT_ROOT / "output" / "final_publish.mp4"
    print(f"7. 最终输出: {final_out}")
    print("================================\n")
    return info


def main() -> None:
    videos = discover_videos()
    if not videos:
        raise SystemExit("input/ 下未找到视频文件")

    preflight = print_preflight(videos)

    yolo_skipped: list[str] = []
    yolo_ran: list[str] = []
    assets: dict = {}
    final_parts: dict[str, str] = {}
    annotated_paths: list[str] = []
    problems: list[str] = []

    for slot, input_video in videos:
        out_dir = slot_output_dir(slot)
        out_dir.mkdir(parents=True, exist_ok=True)
        annotated = out_dir / "annotated.mp4"

        if not has_yolo_outputs(out_dir):
            legacy = PROJECT_ROOT / "output" / f"{input_video.resolve().stem}_annotated.mp4"
            if legacy.is_file():
                try:
                    annotated.symlink_to(legacy.resolve())
                except OSError:
                    shutil.copy2(legacy, annotated)

        if has_yolo_outputs(out_dir):
            yolo_skipped.append(slot)
        else:
            run_yolo(slot, input_video, out_dir)
            yolo_ran.append(slot)

        report = load_report(out_dir / "report.json")
        assets[slot] = {
            "annotated": annotated,
            "original": input_video,
            "report": report,
        }
        annotated_paths.append(str(annotated.resolve()))
        part = build_final_part(slot, assets)
        final_parts[slot] = str(part.resolve())
        print(f"OK final_part: {part}")

    write_formal_script()

    if WORK.exists():
        shutil.rmtree(WORK, ignore_errors=True)
    WORK.mkdir(parents=True, exist_ok=True)

    timeline_clips = build_timeline([s for s, _ in videos], assets, WORK)
    merged = PROJECT_ROOT / "output" / "_merged_timeline.mp4"
    concat_clips(timeline_clips, merged)
    duration = probe_duration(merged)

    subs = PROJECT_ROOT / "output" / "subtitles.srt"
    generate_subtitles_srt(subs, total_duration=duration)

    bgm_path, bgm_copied, bgm_src = ensure_bgm()
    voice_path, voice_missing = resolve_voiceover_only_local()

    if not bgm_path:
        problems.append("bgm_missing=true: 请把动感音乐放到 delta-yolo-analysis/bgm/bgm.mp3")
    if voice_missing:
        problems.append(
            "voiceover_missing=true: 请手动录制 output/voiceover.wav 后重新运行"
        )

    final_out = PROJECT_ROOT / "output" / "final_publish.mp4"
    finalize_publish(
        merged,
        final_out,
        voiceover=voice_path,
        bgm=bgm_path,
        bgm_volume=0.18,
    )

    publish_ready = bool(bgm_path) and duration >= 35.0
    if voice_missing:
        publish_ready = False

    report = {
        "created_at": datetime.now(timezone.utc).isoformat(),
        "input_videos": [str(p) for _, p in videos],
        "annotated_videos": annotated_paths,
        "final_parts": list(final_parts.values()),
        "final_output": str(final_out),
        "duration_seconds": round(probe_duration(final_out), 2),
        "speed_used": SPEED,
        "bgm_used": bool(bgm_path),
        "bgm_missing": not bool(bgm_path),
        "bgm_path": str(bgm_path) if bgm_path else None,
        "bgm_copied_from_assets": bgm_copied,
        "voiceover_used": bool(voice_path),
        "voiceover_missing": voice_missing,
        "voiceover_path": str(voice_path) if voice_path else None,
        "subtitles_used": True,
        "subtitles_path": str(subs),
        "resolution": "1080x1920",
        "yolo_skipped": yolo_skipped,
        "yolo_ran": yolo_ran,
        "publish_ready": publish_ready,
        "problems": problems,
        "detection_note": "当前是 COCO person，不是游戏里真正意义上的 enemy。",
    }
    if not bgm_path:
        report["message_bgm"] = "请把动感音乐放到 delta-yolo-analysis/bgm/bgm.mp3"
    if voice_missing:
        report["message_voiceover"] = "请手动录制 output/voiceover.wav 后重新运行"

    write_json(PROJECT_ROOT / "output" / "edit_report.json", report)

    print("\n=== 完成 ===")
    print(f"成片: {final_out} ({report['duration_seconds']}s)")
    print(f"BGM: {'已混入' if bgm_path else '缺失'}")
    print(f"口播: {'已混入' if voice_path else '缺失（仅字幕）'}")
    print(f"publish_ready: {publish_ready}")
    if problems:
        for p in problems:
            print(f"  - {p}")


if __name__ == "__main__":
    main()
