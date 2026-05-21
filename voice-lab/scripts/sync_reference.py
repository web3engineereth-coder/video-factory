#!/usr/bin/env python3
"""Sync my_ref.wav and prompt_text from a dataset segment."""

from __future__ import annotations

import argparse

from utils_audio import display_path, load_config
from voice_ref import prepare_voice_context, sync_reference_from_segment


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Copy a clean segment to samples/my_ref.wav.")
    parser.add_argument(
        "--segment",
        default="raw_seg_0001.wav",
        help="Filename under dataset/wavs or samples/selected",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    config = load_config()
    ctx = sync_reference_from_segment(args.segment, config)
    print(f"OK: copied -> {display_path(ctx.reference_audio)}")
    print(f"OK: prompt_text: {ctx.prompt_text}")
    print("Update config.yaml voice.reference_segment and voice.prompt_text if needed.")


if __name__ == "__main__":
    main()
