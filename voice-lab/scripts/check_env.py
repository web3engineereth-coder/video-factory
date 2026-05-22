#!/usr/bin/env python
from __future__ import annotations

import importlib
import importlib.util
import platform
import shutil
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
CONFIG_PATH = PROJECT_ROOT / "config.yaml"
REQUIRED_MODULES = ["yaml", "requests", "pydub", "numpy", "soundfile", "tqdm"]


def status_line(level: str, message: str) -> str:
    return f"{level}: {message}"


def load_config_fallback() -> tuple[dict, bool]:
    if not CONFIG_PATH.exists():
        return {}, False
    if importlib.util.find_spec("yaml") is None:
        return {}, False
    yaml = importlib.import_module("yaml")
    return yaml.safe_load(CONFIG_PATH.read_text(encoding="utf-8")) or {}, True


def project_path(value: str | Path) -> Path:
    path = Path(value)
    return path if path.is_absolute() else PROJECT_ROOT / path


def display_path(path: Path) -> str:
    try:
        return path.relative_to(PROJECT_ROOT).as_posix()
    except ValueError:
        return str(path)


def total_wav_duration(directory: Path) -> float:
    if importlib.util.find_spec("soundfile") is None or importlib.util.find_spec("numpy") is None:
        return 0.0
    soundfile = importlib.import_module("soundfile")
    total = 0.0
    for path in directory.glob("*.wav"):
        try:
            info = soundfile.info(str(path))
        except Exception:
            continue
        total += float(getattr(info, "duration", 0.0) or 0.0)
    return total


def main() -> None:
    config, config_loaded = load_config_fallback()
    lines: list[str] = []

    python_version = platform.python_version()
    if tuple(int(part) for part in python_version.split(".")[:2]) >= (3, 11):
        lines.append(status_line("OK", f"Python {python_version}"))
    else:
        lines.append(status_line("ERROR", f"Python {python_version} is too old. Please use Python 3.11+."))

    if shutil.which("ffmpeg"):
        lines.append(status_line("OK", "ffmpeg is installed"))
    else:
        lines.append(status_line("ERROR", "ffmpeg is missing. NEXT STEP: install ffmpeg, for example `brew install ffmpeg`."))

    missing_modules = [name for name in REQUIRED_MODULES if importlib.util.find_spec(name) is None]
    if missing_modules:
        lines.append(status_line("ERROR", f"Missing Python packages: {', '.join(missing_modules)}. NEXT STEP: `pip install -r requirements.txt`."))
    else:
        lines.append(status_line("OK", "Base Python dependencies look installed"))

    paths = config.get("paths", {})
    input_videos_dir = project_path(paths.get("input_videos_dir", "input/videos"))
    raw_audio_dir = project_path(paths.get("raw_audio_dir", "samples/raw_audio"))
    segments_dir = project_path(paths.get("segments_dir", "samples/segments"))
    selected_dir = project_path(paths.get("selected_dir", "samples/selected"))
    dataset_dir = project_path(paths.get("dataset_dir", "dataset"))
    dataset_wavs_dir = dataset_dir / "wavs"
    transcripts_csv = project_path(paths.get("transcripts_csv", "dataset/transcripts.csv"))
    output_dir = project_path(paths.get("output_audio", "output/voice.wav")).parent
    gpt_dir = project_path(config.get("gpt_sovits", {}).get("project_dir", "../GPT-SoVITS"))
    model_dir = project_path(config.get("gpt_sovits", {}).get("output_model_dir", "models/gpt_sovits_my_voice"))

    if input_videos_dir.exists():
        lines.append(status_line("OK", f"Found input videos dir: {display_path(input_videos_dir)}"))
    else:
        lines.append(status_line("WARNING", f"Missing input/videos/: {display_path(input_videos_dir)}. NEXT STEP: put your own videos there."))
    if raw_audio_dir.exists():
        lines.append(status_line("OK", f"Found raw audio dir: {display_path(raw_audio_dir)}"))
    else:
        lines.append(status_line("WARNING", f"Missing raw audio dir: {display_path(raw_audio_dir)}"))
    if segments_dir.exists():
        lines.append(status_line("OK", f"Found segments dir: {display_path(segments_dir)}"))
    else:
        lines.append(status_line("WARNING", f"Missing segments dir: {display_path(segments_dir)}"))
    if selected_dir.exists():
        lines.append(status_line("OK", f"Found selected dir: {display_path(selected_dir)}"))
    else:
        lines.append(status_line("WARNING", f"Missing selected dir: {display_path(selected_dir)}"))
    if transcripts_csv.exists():
        lines.append(status_line("OK", f"Found transcripts CSV: {display_path(transcripts_csv)}"))
    else:
        lines.append(status_line("WARNING", f"Missing transcripts CSV: {display_path(transcripts_csv)}. NEXT STEP: run transcribe_segments.py."))
    if dataset_wavs_dir.exists():
        lines.append(status_line("OK", f"Found dataset wavs dir: {display_path(dataset_wavs_dir)}"))
    else:
        lines.append(status_line("WARNING", f"Missing dataset wavs dir: {display_path(dataset_wavs_dir)}"))
    if output_dir.exists():
        lines.append(status_line("OK", f"Found output dir: {display_path(output_dir)}"))
    else:
        lines.append(status_line("WARNING", f"Missing output dir: {display_path(output_dir)}"))

    if gpt_dir.exists():
        lines.append(status_line("OK", f"Found GPT-SoVITS project dir: {display_path(gpt_dir)}"))
    else:
        lines.append(status_line("WARNING", f"GPT-SoVITS project dir not found: {display_path(gpt_dir)}"))
    if model_dir.exists():
        lines.append(status_line("OK", f"Found model dir: {display_path(model_dir)}"))
    else:
        lines.append(status_line("WARNING", f"Model dir not found yet: {display_path(model_dir)}"))

    if importlib.util.find_spec("requests") is None:
        lines.append(status_line("WARNING", "requests is not installed yet, so GPT-SoVITS API reachability was not checked."))
    else:
        requests = importlib.import_module("requests")
        api_url = str(config.get("gpt_sovits", {}).get("api_url", "http://127.0.0.1:9880/tts"))
        try:
            response = requests.get(api_url, timeout=2)
            lines.append(status_line("OK", f"GPT-SoVITS API responded at {api_url} with HTTP {response.status_code}"))
        except requests.RequestException:
            lines.append(status_line("WARNING", f"GPT-SoVITS API is not reachable at {api_url}. NEXT STEP: start the local API service if needed."))

    selected_duration = total_wav_duration(selected_dir) if selected_dir.exists() else 0.0
    minutes = selected_duration / 60.0
    if importlib.util.find_spec("soundfile") is None or importlib.util.find_spec("numpy") is None:
        lines.append(status_line("WARNING", "Audio duration scan skipped because numpy/soundfile are not installed yet."))
    elif minutes >= 10:
        lines.append(status_line("OK", f"Selected training audio duration: {minutes:.1f} minutes"))
    elif minutes > 0:
        lines.append(status_line("WARNING", f"Selected training audio duration is only {minutes:.1f} minutes. NEXT STEP: aim for 10-30 minutes of clean speech."))
    else:
        lines.append(status_line("WARNING", "No selected training audio yet. NEXT STEP: run batch_extract_audio.py, split_audio.py, and filter_segments.py."))

    if not config_loaded:
        lines.append(status_line("WARNING", "config.yaml was not fully parsed because PyYAML is not installed yet. Safety config check was skipped."))
    elif config.get("safety", {}).get("only_use_own_voice") and not config.get("safety", {}).get("allow_third_party_voice"):
        lines.append(status_line("OK", "Safety boundary is set to only use your own voice"))
    else:
        lines.append(status_line("ERROR", "Safety boundary in config.yaml is too loose."))

    print("\n".join(lines))


if __name__ == "__main__":
    main()
