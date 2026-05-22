#!/usr/bin/env python
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
VOICE_LAB_DIR = ROOT / "voice-lab"
VOICE_LAB_TTS = VOICE_LAB_DIR / "scripts" / "tts.py"
VOICE_LAB_CONFIG = VOICE_LAB_DIR / "config.yaml"


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Generate voice.wav for a video folder from your voice library.")
    parser.add_argument("video_dir", type=Path, help="Path like videos/2026-05-18 ChatGPT Plus 免费了 先别激动.")
    parser.add_argument("--provider", default=None, help="TTS provider, default from meta or gpt_sovits.")
    parser.add_argument("--fallback-provider", default="mock", help="Fallback provider when main provider fails.")
    return parser.parse_args()


def project_path(path: Path) -> Path:
    return path if path.is_absolute() else ROOT / path


def section_text(markdown: str, heading: str) -> str:
    pattern = re.compile(rf"^#\s*{re.escape(heading)}\s*$", re.MULTILINE)
    match = pattern.search(markdown)
    if not match:
        return ""
    start = match.end()
    next_heading = re.search(r"^#\s+", markdown[start:], re.MULTILINE)
    end = start + next_heading.start() if next_heading else len(markdown)
    return markdown[start:end].strip()


def transcript_text(script_path: Path, title: str) -> str:
    if not script_path.exists():
        return title
    markdown = script_path.read_text(encoding="utf-8")
    text = section_text(markdown, "逐字稿").strip()
    return text or title


def run_voice_lab(text_path: Path, ref_path: Path, output_path: Path, provider: str) -> subprocess.CompletedProcess[str]:
    cmd = [
        sys.executable,
        str(VOICE_LAB_TTS),
        "--config",
        str(VOICE_LAB_CONFIG),
        "--text",
        str(text_path),
        "--ref",
        str(ref_path),
        "--output",
        str(output_path),
        "--provider",
        provider,
    ]
    return subprocess.run(cmd, cwd=VOICE_LAB_DIR, text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=False)


def main() -> None:
    args = parse_args()
    video_dir = project_path(args.video_dir)
    meta_path = video_dir / "meta.json"
    script_path = video_dir / "script.md"
    output_path = video_dir / "voice.wav"
    ref_path = ROOT / "assets" / "voice" / "my_ref.wav"

    if not meta_path.exists():
        raise SystemExit(f"Missing meta.json: {meta_path}")
    if not ref_path.exists():
        raise SystemExit(f"Missing voice reference: {ref_path}")
    if not VOICE_LAB_TTS.exists() or not VOICE_LAB_CONFIG.exists():
        raise SystemExit("voice-lab is not available. Please create voice-lab first.")

    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    title = str(meta.get("title") or "")
    provider = args.provider or str(meta.get("voice", {}).get("provider") or "gpt_sovits")
    text = transcript_text(script_path, title)
    if not text.strip():
        raise SystemExit("Script text is empty. Please fill in # 逐字稿 before generating voice.wav.")

    with tempfile.TemporaryDirectory(prefix="make-voice-") as temp_dir:
        text_path = Path(temp_dir) / "script.txt"
        text_path.write_text(text.strip() + "\n", encoding="utf-8")

        result = run_voice_lab(text_path, ref_path, output_path, provider)
        if result.returncode == 0:
            print(result.stdout.strip() or f"created: {output_path.relative_to(ROOT)}")
            return

        fallback = args.fallback_provider.strip()
        if fallback and fallback != provider:
            print("voice provider failed, falling back to mock for pipeline testing.")
            fallback_result = run_voice_lab(text_path, ref_path, output_path, fallback)
            if fallback_result.returncode == 0:
                print(fallback_result.stdout.strip() or f"created: {output_path.relative_to(ROOT)}")
                return

        message = result.stderr.strip() or result.stdout.strip() or "voice generation failed"
        raise SystemExit(message)


if __name__ == "__main__":
    main()
