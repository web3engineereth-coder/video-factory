#!/usr/bin/env python3
"""Generate narration audio via GPT-SoVITS API (default) or mock (test only)."""

from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Run voice-lab TTS. Default: real GPT-SoVITS API, not mock."
    )
    parser.add_argument("--text", default="input/script.txt", help="Input text file.")
    parser.add_argument(
        "--output",
        default=None,
        help="Output wav path (default: output/voice.wav or voice_long.wav with --long).",
    )
    parser.add_argument(
        "--long",
        action="store_true",
        help="Write to output/voice_long.wav (split only if text exceeds max_chunk_chars).",
    )
    parser.add_argument(
        "--provider",
        default="gpt_sovits_api",
        choices=["gpt_sovits_api", "mock"],
        help="Default gpt_sovits_api (real voice). mock is test-only.",
    )
    parser.add_argument(
        "--mock",
        action="store_true",
        help="Shortcut for --provider mock (not your voice).",
    )
    parser.add_argument(
        "--no-split",
        action="store_true",
        help="Pass through to tts.py: single API call, no merge.",
    )
    parser.add_argument(
        "--normalize-tts",
        action="store_true",
        help="Apply config/tts_terms.json (YOLO->悠喽) before synthesis.",
    )
    parser.add_argument(
        "--chinese-friendly",
        action="store_true",
        help="Alias for --normalize-tts.",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    provider = "mock" if args.mock else args.provider
    if provider == "mock":
        print("WARNING: --mock is for pipeline testing only, not your cloned voice.")

    if args.output:
        output = args.output
    elif args.long:
        output = "output/voice_long.wav"
    else:
        output = "output/voice.wav"

    cmd = [
        sys.executable,
        str(PROJECT_ROOT / "scripts" / "tts.py"),
        "--text",
        args.text,
        "--output",
        output,
        "--provider",
        provider,
    ]
    if args.no_split:
        cmd.append("--no-split")
    if args.normalize_tts or args.chinese_friendly:
        cmd.append("--normalize-tts")

    print("Running:", " ".join(cmd))
    subprocess.run(cmd, cwd=PROJECT_ROOT, check=True)


if __name__ == "__main__":
    main()
