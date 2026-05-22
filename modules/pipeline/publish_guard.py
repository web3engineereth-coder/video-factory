from __future__ import annotations

import argparse
import json
import mimetypes
from dataclasses import dataclass
from pathlib import Path

from .path_resolver import get_project_root


@dataclass(frozen=True)
class CheckResult:
    name: str
    ok: bool
    detail: str


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Check whether an export directory is publish-ready.")
    subparsers = parser.add_subparsers(dest="command", required=True)

    check_parser = subparsers.add_parser("check", help="Run publish checks.")
    check_parser.add_argument("--export-dir", required=True)
    return parser.parse_args(argv)


def resolve_cli_path(value: str) -> Path:
    path = Path(value)
    return path if path.is_absolute() else get_project_root() / path


def find_files_by_suffix(export_dir: Path, suffixes: tuple[str, ...]) -> list[Path]:
    return sorted(path for path in export_dir.iterdir() if path.is_file() and path.suffix.lower() in suffixes)


def contains_blocked_reference(export_dir: Path) -> list[str]:
    blocked = ("rejected", "test", "mock", "demo")
    matches: list[str] = []
    for path in export_dir.rglob("*"):
        lowered = path.name.lower()
        if any(token in lowered for token in blocked):
            matches.append(str(path.relative_to(export_dir)))
            continue
        if path.is_file() and path.suffix.lower() in {".md", ".json", ".txt"}:
            text = path.read_text(encoding="utf-8", errors="ignore").lower()
            if any(token in text for token in blocked):
                matches.append(str(path.relative_to(export_dir)))
    return sorted(set(matches))


def has_audio_or_face_note(export_dir: Path) -> tuple[bool, str]:
    audio_files = find_files_by_suffix(export_dir, (".wav", ".mp3", ".m4a", ".aac", ".flac", ".ogg"))
    if audio_files:
        return True, f"audio files found: {', '.join(path.name for path in audio_files)}"

    manifest_path = export_dir / "export_manifest.json"
    if manifest_path.exists():
        try:
            payload = json.loads(manifest_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            payload = {}
        manifest_text = json.dumps(payload, ensure_ascii=False).lower()
        if "face_video" in manifest_text or '"voice_mode": "face"' in manifest_text or '"voice_mode": "mixed"' in manifest_text:
            return True, "face_video or face-oriented voice_mode declared in export_manifest.json"

    note_path = export_dir / "publish_note.md"
    if note_path.exists():
        note_text = note_path.read_text(encoding="utf-8", errors="ignore").lower()
        if "face_video" in note_text or "voice_mode: face" in note_text or "voice_mode: mixed" in note_text:
            return True, "face_video note declared in publish_note.md"

    return False, "missing audio file and missing face_video explanation"


def check_publish(export_dir: Path) -> tuple[list[CheckResult], Path]:
    export_dir.mkdir(parents=True, exist_ok=True)
    results: list[CheckResult] = []

    final_hardsub = export_dir / "final_hardsub.mp4"
    publish_note = export_dir / "publish_note.md"
    export_manifest = export_dir / "export_manifest.json"

    results.append(CheckResult("final_hardsub_exists", final_hardsub.exists(), str(final_hardsub)))
    results.append(CheckResult("publish_note_exists", publish_note.exists(), str(publish_note)))
    results.append(CheckResult("export_manifest_exists", export_manifest.exists(), str(export_manifest)))

    blocked_matches = contains_blocked_reference(export_dir)
    results.append(
        CheckResult(
            "blocked_reference_check",
            not blocked_matches,
            ", ".join(blocked_matches) if blocked_matches else "no rejected/test/mock/demo references found",
        )
    )

    subtitle_files = find_files_by_suffix(export_dir, (".srt", ".ass"))
    results.append(
        CheckResult(
            "subtitle_file_exists",
            bool(subtitle_files),
            ", ".join(path.name for path in subtitle_files) if subtitle_files else "no subtitle file found",
        )
    )

    has_voice, voice_detail = has_audio_or_face_note(export_dir)
    results.append(CheckResult("voice_or_face_note_check", has_voice, voice_detail))

    if final_hardsub.exists():
        media_type = mimetypes.guess_type(final_hardsub.name)[0] or "application/octet-stream"
        results.append(
            CheckResult(
                "final_hardsub_is_video",
                media_type.startswith("video/"),
                f"{final_hardsub.name} -> {media_type}",
            )
        )

    report_path = export_dir / "publish_check_report.md"
    lines = ["# Publish Check Report", ""]
    overall_ok = all(item.ok for item in results)
    lines.append(f"- Result: {'PASS' if overall_ok else 'FAIL'}")
    lines.append(f"- Export dir: `{export_dir}`")
    lines.append("")
    for result in results:
        lines.append(f"- {'PASS' if result.ok else 'FAIL'} {result.name}: {result.detail}")
    report_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return results, report_path


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    if args.command != "check":
        raise SystemExit(f"Unsupported command: {args.command}")
    export_dir = resolve_cli_path(args.export_dir)
    results, report_path = check_publish(export_dir)
    print(json.dumps({"export_dir": str(export_dir), "report": str(report_path)}, ensure_ascii=False, indent=2))
    return 0 if all(item.ok for item in results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
