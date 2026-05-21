#!/usr/bin/env python3
"""Generate voiceover script; optionally copy real voice from voice-lab (no TTS/mock)."""

from __future__ import annotations

import argparse
import json
import shutil
from pathlib import Path

from pipeline_common import PROJECT_ROOT, voice_lab_voice, write_json

DEFAULT_SCRIPT = """我让 AI 用 YOLO 分析了一段三角洲对战视频。
你看，它确实能把画面里的人物框出来。
但这里有个关键问题：
它识别到的是 person，
不是游戏里真正意义上的敌人。
所以这一步只能叫目标检测跑通，
还不能叫 AI 真懂三角洲。
如果想让它识别敌人，
下一步要自己截帧、标注、训练 enemy 模型。
这才是游戏视频 AI 分析真正开始的地方。"""

SECOND_VIDEO_LINE = "这是第二段测试视频，先跑通自动识别和剪辑流程。"


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Create voiceover script and optional wav.")
    parser.add_argument("--video", required=True, help="Source input video path")
    parser.add_argument("--report", required=True, help="YOLO report.json path")
    parser.add_argument("--output-dir", required=True, help="output/video_xx directory")
    parser.add_argument(
        "--slot",
        default=None,
        help="Slot name e.g. video_02 (auto-detected from output-dir if omitted)",
    )
    return parser.parse_args()


def slot_from_output_dir(output_dir: Path) -> str:
    return output_dir.name


def build_script(slot: str) -> str:
    lines = [line.strip() for line in DEFAULT_SCRIPT.strip().splitlines() if line.strip()]
    if slot.endswith("02") or slot == "video_2":
        lines.append(SECOND_VIDEO_LINE)
    return "\n".join(lines) + "\n"


def main() -> None:
    args = parse_args()
    output_dir = Path(args.output_dir).resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    slot = args.slot or slot_from_output_dir(output_dir)

    report_path = Path(args.report)
    report_summary = {}
    if report_path.is_file():
        report_summary = json.loads(report_path.read_text(encoding="utf-8"))

    script_path = output_dir / "voiceover_script.txt"
    script_text = build_script(slot)
    script_path.write_text(script_text, encoding="utf-8")
    print(f"OK: voiceover script -> {script_path}")

    voiceover_wav = output_dir / "voiceover.wav"
    source_voice = voice_lab_voice()
    copied = False
    if source_voice:
        shutil.copy2(source_voice, voiceover_wav)
        copied = True
        print(f"OK: copied real voice from {source_voice} -> {voiceover_wav}")
    else:
        print(
            "NOTE: voice-lab/output/voice.wav not found. "
            "Record your voice and save as:"
        )
        print(f"      {voiceover_wav}")
        print("      (Do not use mock/TTS to fake your voice.)")

    meta = {
        "slot": slot,
        "input_video": str(Path(args.video).resolve()),
        "report": str(report_path.resolve()) if report_path.is_file() else None,
        "voiceover_script": str(script_path),
        "voiceover_wav": str(voiceover_wav) if copied else None,
        "voice_copied_from_voice_lab": copied,
        "tts_used": False,
        "mock_audio_used": False,
        "person_detections": report_summary.get("class_counts", {}).get("person"),
        "detection_note": report_summary.get("detection_note"),
    }
    write_json(output_dir / "voiceover_meta.json", meta)


if __name__ == "__main__":
    main()
