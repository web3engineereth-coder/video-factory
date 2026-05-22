#!/usr/bin/env python
from __future__ import annotations

import argparse
import shutil
import subprocess
import tempfile
from pathlib import Path

import numpy as np
import soundfile as sf


PROJECT_ROOT = Path(__file__).resolve().parents[1]


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Trim and normalize a clean reference voice sample.")
    parser.add_argument("--audio", required=True, help="Input wav path.")
    parser.add_argument("--start", required=True, help="Start time in HH:MM:SS.")
    parser.add_argument("--duration", required=True, help="Duration in HH:MM:SS.")
    parser.add_argument("--output", required=True, help="Output wav path.")
    parser.add_argument("--force", action="store_true", help="Overwrite output if it already exists.")
    return parser.parse_args()


def project_path(value: str) -> Path:
    path = Path(value)
    return path if path.is_absolute() else PROJECT_ROOT / path


def parse_timecode(value: str) -> int:
    parts = value.strip().split(":")
    if len(parts) != 3:
        raise SystemExit(f"Invalid time value: {value}. Expected HH:MM:SS.")
    try:
        hours, minutes, seconds = (int(part) for part in parts)
    except ValueError as exc:
        raise SystemExit(f"Invalid time value: {value}. Expected HH:MM:SS.") from exc
    return ((hours * 60) + minutes) * 60 * 1000 + seconds * 1000


def require_ffmpeg() -> None:
    if shutil.which("ffmpeg") is None:
        raise SystemExit("ffmpeg not found. Please install it first, for example: brew install ffmpeg")


def normalize_peak(audio: np.ndarray) -> np.ndarray:
    peak = float(np.max(np.abs(audio))) if audio.size else 0.0
    if peak <= 1e-9:
        return audio
    return audio * (0.95 / peak)


def main() -> None:
    args = parse_args()
    require_ffmpeg()

    audio_path = project_path(args.audio)
    output_path = project_path(args.output)

    if not audio_path.exists():
        raise SystemExit(f"Input audio not found: {audio_path}")
    if output_path.exists() and not args.force:
        raise SystemExit(f"Output already exists: {output_path}. Re-run with --force to overwrite.")

    start_ms = parse_timecode(args.start)
    duration_ms = parse_timecode(args.duration)
    if duration_ms <= 0:
        raise SystemExit("Duration must be greater than 0.")
    if duration_ms < 10_000:
        print("WARNING: reference clip is shorter than 10 seconds. A 10-30 second sample is usually better.")

    with tempfile.TemporaryDirectory(prefix="voice-lab-sample-") as temp_dir:
        temp_output = Path(temp_dir) / "trimmed.wav"
        cmd = [
            "ffmpeg",
            "-y",
            "-hide_banner",
            "-loglevel",
            "error",
            "-ss",
            f"{start_ms / 1000:.3f}",
            "-t",
            f"{duration_ms / 1000:.3f}",
            "-i",
            str(audio_path),
            "-ac",
            "1",
            "-ar",
            "44100",
            "-c:a",
            "pcm_s16le",
            str(temp_output),
        ]
        result = subprocess.run(cmd, cwd=PROJECT_ROOT, text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=False)
        if result.returncode != 0:
            raise SystemExit(result.stderr.strip() or "ffmpeg sample preparation failed.")

        audio, sample_rate = sf.read(temp_output, always_2d=False)
        if len(audio) < sample_rate * 3:
            raise SystemExit("Trimmed clip is too short. Please choose a longer reference segment.")
        if len(audio) < sample_rate * 10:
            print("WARNING: trimmed clip is shorter than 10 seconds. A 10-30 second sample is usually better.")

        if getattr(audio, "ndim", 1) > 1:
            audio = np.mean(audio, axis=1)
        audio = normalize_peak(np.asarray(audio, dtype=np.float32))

        output_path.parent.mkdir(parents=True, exist_ok=True)
        sf.write(output_path, audio, 44100)
    print(f"OK prepared sample: {output_path}")


if __name__ == "__main__":
    main()
