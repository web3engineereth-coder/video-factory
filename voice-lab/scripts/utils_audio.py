#!/usr/bin/env python
from __future__ import annotations

import importlib
import importlib.util
import math
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Any


PROJECT_ROOT = Path(__file__).resolve().parents[1]


@dataclass(frozen=True)
class AudioStats:
    duration_seconds: float
    rms_db: float
    peak: float
    clipped_ratio: float
    silence_ratio: float


def require_module(module_name: str, package_hint: str | None = None):
    module = safe_import(module_name)
    if module is None:
        hint = package_hint or module_name
        raise SystemExit(f"Missing Python package: {module_name}. Please install it first, for example: pip install {hint}")
    return module


def project_path(value: str | Path) -> Path:
    path = Path(value)
    return path if path.is_absolute() else PROJECT_ROOT / path


def display_path(path: Path) -> str:
    try:
        return path.relative_to(PROJECT_ROOT).as_posix()
    except ValueError:
        return str(path)


def load_config(config_path: str | Path = "config.yaml") -> dict:
    yaml = require_module("yaml", "pyyaml")
    path = project_path(config_path)
    if not path.exists():
        raise SystemExit(f"Config not found: {path}")
    return yaml.safe_load(path.read_text(encoding="utf-8")) or {}


def require_binary(name: str) -> None:
    if shutil.which(name) is None:
        raise SystemExit(f"{name} not found. Please install it first, for example: brew install ffmpeg")


def run(cmd: list[str], *, cwd: Path | None = None) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        cmd,
        cwd=cwd or PROJECT_ROOT,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        check=False,
    )


def parse_timecode(value: str) -> float:
    parts = value.strip().split(":")
    if len(parts) != 3:
        raise SystemExit(f"Invalid time value: {value}. Expected HH:MM:SS.")
    try:
        hours, minutes, seconds = (int(part) for part in parts)
    except ValueError as exc:
        raise SystemExit(f"Invalid time value: {value}. Expected HH:MM:SS.") from exc
    return float(hours * 3600 + minutes * 60 + seconds)


def probe_duration(path: Path) -> float:
    result = run(
        [
            "ffprobe",
            "-v",
            "error",
            "-show_entries",
            "format=duration",
            "-of",
            "default=noprint_wrappers=1:nokey=1",
            str(path),
        ]
    )
    if result.returncode != 0:
        raise SystemExit(result.stderr.strip() or f"Could not probe duration: {path}")
    try:
        return max(0.0, float(result.stdout.strip()))
    except ValueError as exc:
        raise SystemExit(f"Could not parse duration for {path}") from exc


def load_audio(path: Path) -> tuple[Any, int]:
    np = require_module("numpy")
    sf = require_module("soundfile")
    audio, sample_rate = sf.read(path, always_2d=False)
    if getattr(audio, "ndim", 1) > 1:
        audio = np.mean(audio, axis=1)
    return np.asarray(audio, dtype=np.float32), int(sample_rate)


def save_audio(path: Path, audio: Any, sample_rate: int) -> None:
    np = require_module("numpy")
    sf = require_module("soundfile")
    path.parent.mkdir(parents=True, exist_ok=True)
    sf.write(path, np.asarray(audio, dtype=np.float32), sample_rate)


def normalize_peak(audio: Any, target_peak: float = 0.95):
    np = require_module("numpy")
    peak = float(np.max(np.abs(audio))) if audio.size else 0.0
    if peak <= 1e-9:
        return audio
    return audio * (target_peak / peak)


def rms_db(audio: Any) -> float:
    np = require_module("numpy")
    if audio.size == 0:
        return -120.0
    rms = float(np.sqrt(np.mean(np.square(audio))))
    if rms <= 1e-12:
        return -120.0
    return 20.0 * math.log10(rms)


def moving_rms(audio: Any, window_size: int):
    np = require_module("numpy")
    if audio.size == 0:
        return np.zeros(0, dtype=np.float32)
    window_size = max(1, min(window_size, audio.size))
    squared = np.square(audio)
    kernel = np.ones(window_size, dtype=np.float32) / float(window_size)
    return np.sqrt(np.convolve(squared, kernel, mode="same"))


def audio_stats(audio: Any, sample_rate: int, silence_threshold_db: float) -> AudioStats:
    np = require_module("numpy")
    peak = float(np.max(np.abs(audio))) if audio.size else 0.0
    clipped_ratio = float(np.mean(np.abs(audio) >= 0.99)) if audio.size else 0.0
    rms_value = rms_db(audio)
    window = max(1, int(sample_rate * 0.05))
    local_rms = moving_rms(audio, window)
    silence_linear = 10 ** (silence_threshold_db / 20.0)
    silence_ratio = float(np.mean(local_rms <= silence_linear)) if local_rms.size else 1.0
    duration_seconds = len(audio) / float(sample_rate) if sample_rate else 0.0
    return AudioStats(
        duration_seconds=duration_seconds,
        rms_db=rms_value,
        peak=peak,
        clipped_ratio=clipped_ratio,
        silence_ratio=silence_ratio,
    )


def split_on_silence(
    audio: Any,
    sample_rate: int,
    silence_threshold_db: float,
    min_silence_seconds: float = 0.5,
) -> list[tuple[int, int]]:
    if audio.size == 0:
        return []
    silence_linear = 10 ** (silence_threshold_db / 20.0)
    window = max(1, int(sample_rate * 0.05))
    envelope = moving_rms(audio, window)
    quiet = envelope <= silence_linear
    min_quiet_frames = max(1, int(min_silence_seconds * sample_rate))
    spans: list[tuple[int, int]] = []
    start = None
    for index, is_quiet in enumerate(quiet):
        if is_quiet and start is None:
            start = index
        elif not is_quiet and start is not None:
            if index - start >= min_quiet_frames:
                spans.append((start, index))
            start = None
    if start is not None and len(quiet) - start >= min_quiet_frames:
        spans.append((start, len(quiet)))

    segments: list[tuple[int, int]] = []
    cursor = 0
    for quiet_start, quiet_end in spans:
        split_point = (quiet_start + quiet_end) // 2
        if split_point > cursor:
            segments.append((cursor, split_point))
        cursor = split_point
    if cursor < len(audio):
        segments.append((cursor, len(audio)))
    return [(start, end) for start, end in segments if end > start]


def fixed_chunks(audio: Any, sample_rate: int, chunk_seconds: float) -> list[tuple[int, int]]:
    if audio.size == 0:
        return []
    chunk_size = max(1, int(sample_rate * chunk_seconds))
    segments = []
    start = 0
    while start < len(audio):
        end = min(len(audio), start + chunk_size)
        segments.append((start, end))
        start = end
    return segments


def slice_audio(audio: Any, start: int, end: int):
    np = require_module("numpy")
    return np.asarray(audio[start:end], dtype=np.float32)


def safe_import(module_name: str):
    spec = importlib.util.find_spec(module_name)
    if spec is None:
        return None
    return importlib.import_module(module_name)
