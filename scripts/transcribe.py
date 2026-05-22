#!/usr/bin/env python
from __future__ import annotations

import argparse
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from faster_whisper import WhisperModel

from common import ROOT, project_path


DEFAULT_CONFIG = ROOT / "content" / "episodes" / "episode01.json"


@dataclass(frozen=True)
class Segment:
    start: float
    end: float
    text: str


def load_config(path: Path) -> dict[str, Any]:
    config_path = project_path(path)
    if not config_path.exists():
        raise SystemExit(f"Config file not found: {config_path}")
    return json.loads(config_path.read_text(encoding="utf-8"))


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Transcribe episode audio with faster-whisper for timing reference.")
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    parser.add_argument("--model", default=None)
    return parser.parse_args()


def output_path(config: dict[str, Any], key: str, fallback: str) -> Path:
    return project_path(config.get("outputs", {}).get(key, fallback))


def format_timestamp(seconds: float) -> str:
    total_ms = max(0, round(seconds * 1000))
    hours, remainder = divmod(total_ms, 3_600_000)
    minutes, remainder = divmod(remainder, 60_000)
    secs, millis = divmod(remainder, 1000)
    return f"{hours:02d}:{minutes:02d}:{secs:02d},{millis:03d}"


def srt_block(index: int, segment: Segment) -> str:
    return "\n".join(
        [
            str(index),
            f"{format_timestamp(segment.start)} --> {format_timestamp(segment.end)}",
            segment.text,
        ]
    )


def transcribe(input_path: Path, model_name: str) -> list[Segment]:
    if not input_path.exists():
        raise SystemExit(f"Input video not found: {input_path}")
    print(f"Transcribing timing reference with faster-whisper model={model_name}, language=zh ...")
    model = WhisperModel(model_name, device="cpu", compute_type="int8")
    raw_segments, info = model.transcribe(str(input_path), language="zh", vad_filter=True, beam_size=5)
    segments: list[Segment] = []
    for segment in raw_segments:
        text = segment.text.strip()
        if text:
            segments.append(Segment(float(segment.start), float(segment.end), text))
    print(f"Detected language={info.language} probability={info.language_probability:.2f}")
    return segments


def write_outputs(segments: list[Segment], txt_paths: list[Path], srt_paths: list[Path]) -> None:
    transcript = "\n".join(segment.text for segment in segments) + ("\n" if segments else "")
    srt = "\n\n".join(srt_block(index, segment) for index, segment in enumerate(segments, start=1))
    if srt:
        srt += "\n"
    for path in txt_paths:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(transcript, encoding="utf-8")
    for path in srt_paths:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(srt, encoding="utf-8")


def main() -> None:
    args = parse_args()
    config = load_config(args.config)
    episode = str(config.get("episode", "01")).zfill(2)
    input_path = project_path(config.get("input", f"input/raw{episode}.mp4"))
    model_name = str(args.model or config.get("transcription", {}).get("model", "small"))
    whisper_txt = output_path(config, "whisper_txt", f"work/episode{episode}/whisper_raw.txt")
    whisper_srt = output_path(config, "whisper_srt", f"work/episode{episode}/whisper_raw.srt")
    raw_txt = output_path(config, "raw_txt", f"output/raw{episode}.txt")
    raw_srt = output_path(config, "raw_srt", f"output/raw{episode}.srt")
    segments = transcribe(input_path, model_name)
    write_outputs(segments, [whisper_txt, raw_txt], [whisper_srt, raw_srt])
    print(f"Wrote Whisper reference transcript: {whisper_txt}")
    print(f"Wrote Whisper reference subtitles: {whisper_srt}")
    print(f"Mirrored reference transcript: {raw_txt}")
    print(f"Mirrored reference subtitles: {raw_srt}")


if __name__ == "__main__":
    main()
