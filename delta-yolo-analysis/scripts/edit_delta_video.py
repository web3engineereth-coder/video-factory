#!/usr/bin/env python3
"""Edit Delta gameplay video: crop vertical, speed-up, BGM, voiceover, optional subtitles."""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
from datetime import datetime, timezone
from pathlib import Path

from pipeline_common import resolve_bgm, write_json

TARGET_W = 1080
TARGET_H = 1920


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Edit Delta video into publishable short.")
    parser.add_argument("--input", required=True, help="Original input video (for metadata)")
    parser.add_argument(
        "--annotated",
        default=None,
        help="Annotated video path (preferred source if exists)",
    )
    parser.add_argument("--output", required=True, help="Final output mp4 path")
    parser.add_argument("--voiceover", default=None, help="Voiceover wav path (optional)")
    parser.add_argument("--bgm", default=None, help="BGM audio file path")
    parser.add_argument("--subtitles", default=None, help="SRT subtitles path")
    parser.add_argument("--speed", type=float, default=1.15)
    parser.add_argument("--bgm-volume", type=float, default=0.18)
    parser.add_argument("--game-volume", type=float, default=0.25)
    parser.add_argument("--voice-volume", type=float, default=1.0)
    parser.add_argument("--report", default=None, help="edit_report.json path")
    return parser.parse_args()


def require_tool(name: str) -> str:
    path = shutil.which(name)
    if not path:
        raise SystemExit(f"{name} not found in PATH. Install ffmpeg/ffprobe to edit videos.")
    return path


def probe_size(video: Path) -> tuple[int, int]:
    ffprobe = require_tool("ffprobe")
    cmd = [
        ffprobe,
        "-v",
        "error",
        "-select_streams",
        "v:0",
        "-show_entries",
        "stream=width,height",
        "-of",
        "csv=p=0:s=x",
        str(video),
    ]
    result = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if result.returncode != 0 or "x" not in result.stdout:
        return 1920, 1080
    w, h = result.stdout.strip().split("x")
    return int(w), int(h)


def has_audio_stream(video: Path) -> bool:
    ffprobe = require_tool("ffprobe")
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
        str(video),
    ]
    result = subprocess.run(cmd, capture_output=True, text=True, check=False)
    return "audio" in result.stdout


def crop_scale_filter(width: int, height: int) -> str:
    if width >= height:
        return f"scale=-1:{TARGET_H},crop={TARGET_W}:{TARGET_H}:(iw-{TARGET_W})/2:0"
    return f"scale={TARGET_W}:-1,crop={TARGET_W}:{TARGET_H}:0:(ih-{TARGET_H})/2"


def run_ffmpeg(cmd: list[str]) -> None:
    print("Running:", " ".join(cmd))
    subprocess.run(cmd, check=True)


def build_video_only(
    ffmpeg: str,
    source: Path,
    temp_video: Path,
    speed: float,
    crop_vf: str,
) -> None:
    vf = f"{crop_vf},setpts=PTS/{speed}"
    run_ffmpeg(
        [
            ffmpeg,
            "-y",
            "-i",
            str(source),
            "-an",
            "-vf",
            vf,
            "-c:v",
            "libx264",
            "-preset",
            "fast",
            "-crf",
            "20",
            "-pix_fmt",
            "yuv420p",
            str(temp_video),
        ]
    )


def build_mixed_audio(
    ffmpeg: str,
    source: Path,
    temp_audio: Path,
    *,
    speed: float,
    bgm: Path | None,
    voiceover: Path | None,
    bgm_volume: float,
    game_volume: float,
    voice_volume: float,
    source_has_audio: bool,
) -> None:
    inputs: list[str] = []
    filters: list[str] = []
    mix_inputs: list[str] = []
    input_index = 0

    if source_has_audio:
        inputs.extend(["-i", str(source)])
        filters.append(
            f"[{input_index}:a]volume={game_volume},atempo={speed}[game]"
        )
        mix_inputs.append("[game]")
        input_index += 1

    if bgm:
        inputs.extend(["-i", str(bgm)])
        filters.append(
            f"[{input_index}:a]volume={bgm_volume},aloop=loop=-1:size=2e+09[bgm]"
        )
        mix_inputs.append("[bgm]")
        input_index += 1

    if voiceover and voiceover.is_file():
        inputs.extend(["-i", str(voiceover)])
        filters.append(f"[{input_index}:a]volume={voice_volume}[voice]")
        mix_inputs.append("[voice]")
        input_index += 1

    if not mix_inputs:
        raise RuntimeError("No audio sources available for mixing.")

    if len(mix_inputs) == 1:
        filters.append(
            f"{mix_inputs[0]}aformat=sample_fmts=fltp:sample_rates=44100:channel_layouts=stereo[outa]"
        )
    else:
        joined = "".join(mix_inputs)
        filters.append(
            f"{joined}amix=inputs={len(mix_inputs)}:duration=first:dropout_transition=2[outa]"
        )

    run_ffmpeg(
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
            str(temp_audio),
        ]
    )


def mux_video_audio_subs(
    ffmpeg: str,
    video: Path,
    audio: Path | None,
    output: Path,
    subtitles: Path | None,
) -> None:
    cmd = [ffmpeg, "-y", "-i", str(video)]
    map_args: list[str] = []
    if audio and audio.is_file():
        cmd.extend(["-i", str(audio)])
        map_args = ["-map", "0:v:0", "-map", "1:a:0", "-shortest"]
    else:
        map_args = ["-map", "0:v:0"]

    vf_parts: list[str] = []
    if subtitles and subtitles.is_file():
        escaped = str(subtitles).replace(":", "\\:").replace("'", "\\'")
        style = (
            "FontSize=22,PrimaryColour=&H00FFFFFF,OutlineColour=&H00000000,"
            "Outline=2,BorderStyle=1,Alignment=2,MarginV=72"
        )
        vf_parts.append(f"subtitles='{escaped}':force_style='{style}'")

    if vf_parts:
        cmd.extend(["-vf", ",".join(vf_parts)])

    cmd.extend(map_args)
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
    if audio and audio.is_file():
        cmd.extend(["-c:a", "aac", "-b:a", "192k"])
    cmd.append(str(output))
    run_ffmpeg(cmd)


def main() -> None:
    args = parse_args()
    ffmpeg = require_tool("ffmpeg")

    input_path = Path(args.input).resolve()
    annotated_path = Path(args.annotated).resolve() if args.annotated else None
    output_path = Path(args.output).resolve()
    output_path.parent.mkdir(parents=True, exist_ok=True)

    if annotated_path and annotated_path.is_file():
        video_source = annotated_path
        source_used = "annotated"
    else:
        video_source = input_path
        source_used = "original"
    if not video_source.is_file():
        raise SystemExit(f"Source video not found: {video_source}")
    # Annotated mp4 from OpenCV has no audio; always take game sound from original input.
    audio_source = input_path

    voiceover_path = Path(args.voiceover).resolve() if args.voiceover else None
    has_voice = voiceover_path is not None and voiceover_path.is_file()

    bgm_path = Path(args.bgm).resolve() if args.bgm else resolve_bgm()
    has_bgm = bgm_path is not None and bgm_path.is_file()

    subtitles_path = Path(args.subtitles).resolve() if args.subtitles else None
    if subtitles_path is None:
        candidate = output_path.parent / "subtitles.srt"
        if candidate.is_file():
            subtitles_path = candidate

    report_path = (
        Path(args.report).resolve()
        if args.report
        else output_path.parent / "edit_report.json"
    )

    width, height = probe_size(video_source)
    crop_vf = crop_scale_filter(width, height)
    work_dir = output_path.parent / "_edit_tmp"
    work_dir.mkdir(parents=True, exist_ok=True)
    temp_video = work_dir / "video_scaled.mp4"
    temp_audio = work_dir / "mixed_audio.m4a"

    errors: list[str] = []
    source_has_audio = has_audio_stream(audio_source)
    audio_built = False

    try:
        build_video_only(ffmpeg, video_source, temp_video, args.speed, crop_vf)

        if has_bgm or has_voice or source_has_audio:
            try:
                build_mixed_audio(
                    ffmpeg,
                    audio_source,
                    temp_audio,
                    speed=args.speed,
                    bgm=bgm_path if has_bgm else None,
                    voiceover=voiceover_path if has_voice else None,
                    bgm_volume=args.bgm_volume,
                    game_volume=args.game_volume,
                    voice_volume=args.voice_volume,
                    source_has_audio=source_has_audio,
                )
                audio_built = True
            except subprocess.CalledProcessError as exc:
                errors.append(f"audio_mix_failed: {exc}")
        else:
            errors.append("no_audio_sources")

        mux_video_audio_subs(
            ffmpeg,
            temp_video,
            temp_audio if audio_built else None,
            output_path,
            subtitles_path,
        )
    finally:
        if work_dir.is_dir():
            shutil.rmtree(work_dir, ignore_errors=True)

    report = {
        "created_at": datetime.now(timezone.utc).isoformat(),
        "input_video": str(input_path),
        "annotated_video": str(annotated_path) if annotated_path else None,
        "source_used": source_used,
        "video_source_path": str(video_source),
        "audio_source_path": str(audio_source),
        "output_video": str(output_path),
        "target_resolution": f"{TARGET_W}x{TARGET_H}",
        "speed": args.speed,
        "bgm_used": has_bgm,
        "bgm_path": str(bgm_path) if has_bgm else None,
        "bgm_volume": args.bgm_volume if has_bgm else None,
        "game_volume": args.game_volume,
        "source_has_audio": source_has_audio,
        "voiceover_used": has_voice,
        "voiceover_path": str(voiceover_path) if has_voice else None,
        "voice_volume": args.voice_volume if has_voice else None,
        "subtitles_burned": bool(subtitles_path and subtitles_path.is_file()),
        "subtitles_path": str(subtitles_path) if subtitles_path and subtitles_path.is_file() else None,
        "errors": errors,
    }
    if not has_bgm:
        report["bgm_hint"] = "Place music at delta-yolo-analysis/bgm/bgm.mp3 (local only)."
    if not has_voice:
        report["voiceover_hint"] = (
            "Save manual recording as output/video_xx/voiceover.wav and re-run edit."
        )

    write_json(report_path, report)
    print(f"Done. Final video: {output_path}")
    print(f"Edit report: {report_path}")
    if not has_bgm:
        print("NOTE: BGM skipped — add bgm/bgm.mp3 and re-run.")
    if not has_voice:
        print("NOTE: Voiceover skipped — record voiceover.wav or use voice-lab/output/voice.wav.")


if __name__ == "__main__":
    main()
