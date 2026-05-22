from __future__ import annotations

import wave
from pathlib import Path

from .tts_config import TtsConfig


def wav_duration_seconds(path: Path) -> float:
    with wave.open(str(path), "rb") as handle:
        frames = handle.getnframes()
        framerate = handle.getframerate()
        if framerate <= 0:
            return 0.0
        return frames / float(framerate)


def build_tts_check_report(
    path: Path,
    *,
    voiceover_wav: Path,
    voiceover_txt: Path,
    expected_text: str,
    forbidden_keywords: list[str],
) -> dict:
    checks: list[str] = []
    success = True
    duration = 0.0

    if not voiceover_wav.is_file():
        checks.append("- voiceover.wav: missing")
        success = False
    else:
        checks.append("- voiceover.wav: exists")
        if voiceover_wav.stat().st_size <= 0:
            checks.append("- voiceover.wav size: invalid (0 bytes)")
            success = False
        else:
            checks.append(f"- voiceover.wav size_bytes: `{voiceover_wav.stat().st_size}`")
        lower_name = voiceover_wav.name.lower()
        matched = [word for word in forbidden_keywords if word in lower_name]
        if matched:
            checks.append(f"- filename forbidden keywords: {matched}")
            success = False
        try:
            duration = wav_duration_seconds(voiceover_wav)
            checks.append(f"- duration_seconds: `{duration:.2f}`")
            if duration < 20 or duration > 60:
                checks.append("- duration suitability: warning (not in 20-60 second rough range)")
            else:
                checks.append("- duration suitability: ok")
        except Exception as exc:
            checks.append(f"- duration readable: no ({exc})")
            success = False

    if not voiceover_txt.is_file():
        checks.append("- voiceover.txt: missing")
        success = False
    else:
        actual_text = voiceover_txt.read_text(encoding="utf-8").strip()
        if actual_text != expected_text.strip():
            checks.append("- voiceover.txt consistency: mismatch with normalized input script")
            success = False
        else:
            checks.append("- voiceover.txt consistency: ok")

    lines = [
        "# TTS Check Report",
        "",
        *checks,
        "",
        f"- success: `{'yes' if success else 'no'}`",
    ]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return {"success": success, "duration_seconds": duration, "report_path": str(path)}
