#!/usr/bin/env python
from __future__ import annotations

import argparse
import json
import re
from dataclasses import dataclass
from difflib import SequenceMatcher
from pathlib import Path
from typing import Any

from common import ROOT, project_path


DEFAULT_CONFIG = ROOT / "content" / "episodes" / "episode01.json"


@dataclass(frozen=True)
class WhisperSegment:
    index: int
    start: float
    end: float
    text: str


def load_config(path: Path) -> dict[str, Any]:
    config_path = project_path(path)
    if not config_path.exists():
        raise SystemExit(f"Config file not found: {config_path}")
    return json.loads(config_path.read_text(encoding="utf-8"))


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Align manual script segments to Whisper timing references.")
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    return parser.parse_args()


def output_path(config: dict[str, Any], key: str, fallback: str) -> Path:
    return project_path(config.get("outputs", {}).get(key, fallback))


def normalize(text: str) -> str:
    text = text.lower()
    return "".join(re.findall(r"[\u4e00-\u9fff0-9a-z]+", text))


def parse_timestamp(value: str) -> float:
    hours, minutes, rest = value.split(":")
    seconds, millis = rest.split(",")
    return int(hours) * 3600 + int(minutes) * 60 + int(seconds) + int(millis) / 1000


def format_timestamp(seconds: float) -> str:
    total_ms = max(0, round(seconds * 1000))
    hours, remainder = divmod(total_ms, 3_600_000)
    minutes, remainder = divmod(remainder, 60_000)
    secs, millis = divmod(remainder, 1000)
    return f"{hours:02d}:{minutes:02d}:{secs:02d},{millis:03d}"


def parse_srt(path: Path) -> list[WhisperSegment]:
    if not path.exists():
        raise SystemExit(f"Whisper SRT not found: {path}")
    text = path.read_text(encoding="utf-8").strip()
    if not text:
        raise SystemExit(f"Whisper SRT is empty: {path}")
    segments: list[WhisperSegment] = []
    for block in re.split(r"\n\s*\n", text):
        lines = [line.strip() for line in block.splitlines() if line.strip()]
        if len(lines) < 3 or "-->" not in lines[1]:
            continue
        start_text, end_text = [part.strip() for part in lines[1].split("-->", 1)]
        segments.append(
            WhisperSegment(
                index=int(lines[0]) if lines[0].isdigit() else len(segments) + 1,
                start=parse_timestamp(start_text),
                end=parse_timestamp(end_text),
                text="".join(lines[2:]),
            )
        )
    if not segments:
        raise SystemExit(f"No usable Whisper segments found in: {path}")
    return segments


def load_script_segments(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        raise SystemExit(f"Script segments not found: {path}. Run parse_script.py first.")
    segments = json.loads(path.read_text(encoding="utf-8"))
    if not segments:
        raise SystemExit(f"Script segments file is empty: {path}")
    return segments


def char_timeline(segments: list[WhisperSegment]) -> tuple[str, list[dict[str, Any]]]:
    chars: list[str] = []
    timeline: list[dict[str, Any]] = []
    for segment in segments:
        normalized = normalize(segment.text)
        if not normalized:
            continue
        duration = max(0.05, segment.end - segment.start)
        unit = duration / len(normalized)
        for offset, char in enumerate(normalized):
            chars.append(char)
            timeline.append(
                {
                    "start": segment.start + offset * unit,
                    "end": segment.start + (offset + 1) * unit,
                    "whisper_index": segment.index,
                    "text": segment.text,
                }
            )
    if not chars:
        raise SystemExit("Whisper text normalizes to an empty alignment timeline.")
    return "".join(chars), timeline


def best_span(script_norm: str, reference: str, cursor: int) -> tuple[int, int, float]:
    if not script_norm:
        return cursor, cursor, 0.0
    ref_len = len(reference)
    search_start = max(0, cursor - 8)
    search_end = min(ref_len, cursor + max(60, len(script_norm) * 4))
    min_len = max(1, round(len(script_norm) * 0.45))
    max_len = max(min_len + 1, round(len(script_norm) * 1.9))
    best = (cursor, min(ref_len, cursor + min_len), -1.0)
    for start in range(search_start, search_end):
        max_candidate_end = min(ref_len, start + max_len)
        for end in range(start + min_len, max_candidate_end + 1):
            candidate = reference[start:end]
            ratio = SequenceMatcher(None, script_norm, candidate).ratio()
            # Prefer spans near the current cursor when scores tie.
            ratio -= abs(start - cursor) * 0.001
            if ratio > best[2]:
                best = (start, end, ratio)
    return best[0], best[1], max(0.0, min(1.0, best[2]))


def load_manual_fixes(config: dict[str, Any]) -> dict[int, dict[str, Any]]:
    episode = str(config.get("episode", "01")).zfill(2)
    path = ROOT / "work" / f"episode{episode}" / "alignment_manual_fix.json"
    if not path.exists():
        return {}
    fixes = json.loads(path.read_text(encoding="utf-8"))
    return {int(item["script_index"]): item for item in fixes}


def align(config: dict[str, Any]) -> tuple[list[dict[str, Any]], str]:
    episode = str(config.get("episode", "01")).zfill(2)
    script_path = output_path(config, "script_segments", f"work/episode{episode}/script_segments.json")
    whisper_srt = output_path(config, "whisper_srt", f"work/episode{episode}/whisper_raw.srt")
    script_segments = load_script_segments(script_path)
    whisper_segments = parse_srt(whisper_srt)
    reference, timeline = char_timeline(whisper_segments)
    min_confidence = float(config.get("alignment", {}).get("min_confidence", 0.72))
    pause = float(config.get("alignment", {}).get("pause_between_segments", 0.15))
    manual_fixes = load_manual_fixes(config)
    rows: list[dict[str, Any]] = []
    cursor = 0
    previous_end = 0.0
    for item in script_segments:
        script_index = int(item["index"])
        script_text = str(item["text"])
        script_norm = normalize(script_text)
        start_i, end_i, confidence = best_span(script_norm, reference, cursor)
        if end_i <= start_i:
            start = previous_end
            end = previous_end + max(0.8, len(script_text) * 0.11)
            matched_indices: list[int] = []
            whisper_text = ""
        else:
            start = timeline[start_i]["start"]
            end = timeline[end_i - 1]["end"]
            matched_indices = sorted({int(row["whisper_index"]) for row in timeline[start_i:end_i]})
            whisper_text = " / ".join(dict.fromkeys(str(row["text"]) for row in timeline[start_i:end_i]))
        start = max(previous_end, start)
        end = max(start + 0.45, end)
        if script_index in manual_fixes:
            fix = manual_fixes[script_index]
            start = float(fix["start"])
            end = float(fix["end"])
            confidence = 1.0
            status = "manual"
        elif confidence >= min_confidence:
            status = "ok"
        elif confidence >= 0.45:
            status = "low_confidence"
        else:
            status = "unmatched"
        rows.append(
            {
                "script_index": script_index,
                "script_text": script_text,
                "matched_whisper_indices": matched_indices,
                "whisper_text": whisper_text,
                "start": round(start, 3),
                "end": round(end, 3),
                "confidence": round(confidence, 3),
                "status": status,
            }
        )
        cursor = max(cursor, end_i)
        previous_end = max(previous_end + pause, end)
    conclusion = report_conclusion(config, rows)
    return rows, conclusion


def srt_block(index: int, start: float, end: float, text: str) -> str:
    return "\n".join([str(index), f"{format_timestamp(start)} --> {format_timestamp(end)}", text])


def write_final_srt(rows: list[dict[str, Any]], path: Path) -> None:
    blocks = [
        srt_block(index, float(row["start"]), float(row["end"]), str(row["script_text"]))
        for index, row in enumerate(rows, start=1)
    ]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n\n".join(blocks) + "\n", encoding="utf-8")


def report_conclusion(config: dict[str, Any], rows: list[dict[str, Any]]) -> str:
    max_unmatched_ratio = float(config.get("alignment", {}).get("max_unmatched_ratio", 0.25))
    bad = [row for row in rows if row["status"] in {"low_confidence", "unmatched"}]
    unmatched = [row for row in rows if row["status"] == "unmatched"]
    if not rows:
        return "REVIEW_REQUIRED"
    if len(unmatched) / len(rows) > max_unmatched_ratio:
        return "REVIEW_REQUIRED"
    if len(bad) / len(rows) > max_unmatched_ratio:
        return "REVIEW_REQUIRED"
    return "PASS"


def write_report(config: dict[str, Any], rows: list[dict[str, Any]], conclusion: str, path: Path) -> None:
    total = len(rows)
    ok = sum(1 for row in rows if row["status"] in {"ok", "manual"})
    low = sum(1 for row in rows if row["status"] == "low_confidence")
    unmatched = sum(1 for row in rows if row["status"] == "unmatched")
    lines = [
        "# Alignment Report",
        "",
        f"- Conclusion: {conclusion}",
        f"- Manual script segments: {total}",
        f"- Matched segments: {ok}",
        f"- Low confidence segments: {low}",
        f"- Unmatched segments: {unmatched}",
        "",
        "## Low Confidence / Unmatched Segments",
    ]
    problem_rows = [row for row in rows if row["status"] in {"low_confidence", "unmatched"}]
    if not problem_rows:
        lines.append("")
        lines.append("None.")
    for row in problem_rows:
        lines += [
            "",
            f"### Segment {row['script_index']} - {row['status']}",
            f"- Manual: {row['script_text']}",
            f"- Whisper: {row.get('whisper_text', '')}",
            f"- Time: {row['start']:.3f}s -> {row['end']:.3f}s",
            f"- Confidence: {row['confidence']:.3f}",
        ]
    lines += [
        "",
        "## Next Step",
        "PASS: 可以进入剪辑。" if conclusion == "PASS" else "REVIEW_REQUIRED: 请检查本报告，必要时编辑 work/episode01/alignment_manual_fix.json 后重新运行。",
    ]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> None:
    args = parse_args()
    config = load_config(args.config)
    episode = str(config.get("episode", "01")).zfill(2)
    alignment_path = output_path(config, "alignment", f"work/episode{episode}/alignment.json")
    report_path = output_path(config, "alignment_report", f"work/episode{episode}/alignment_report.md")
    srt_path = output_path(config, "final_srt_before_cut", f"work/episode{episode}/final_subtitles_before_cut.srt")
    rows, conclusion = align(config)
    alignment_path.parent.mkdir(parents=True, exist_ok=True)
    alignment_path.write_text(json.dumps(rows, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    write_report(config, rows, conclusion, report_path)
    write_final_srt(rows, srt_path)
    print(f"Alignment: {alignment_path}")
    print(f"Report: {report_path}")
    print(f"Pre-cut subtitles: {srt_path}")
    print(f"Conclusion: {conclusion}")


if __name__ == "__main__":
    main()
