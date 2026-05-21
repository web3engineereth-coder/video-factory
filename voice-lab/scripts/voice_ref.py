"""Reference audio and prompt_text resolution for GPT-SoVITS zero-shot."""

from __future__ import annotations

import csv
import hashlib
import shutil
from dataclasses import dataclass, field
from pathlib import Path

from utils_audio import display_path, load_audio, project_path, save_audio, split_on_silence


@dataclass
class VoiceContext:
    reference_audio: Path
    prompt_text: str
    source_segment: str | None = None
    warnings: list[str] = field(default_factory=list)


def file_md5(path: Path) -> str:
    return hashlib.md5(path.read_bytes()).hexdigest()


def load_transcripts(csv_path: Path) -> dict[str, str]:
    if not csv_path.exists():
        return {}
    with csv_path.open(encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        return {
            str(row.get("filename", "")).strip(): str(row.get("text", "")).strip()
            for row in reader
            if str(row.get("filename", "")).strip()
        }


def find_segment_by_hash(ref_path: Path, search_dirs: list[Path]) -> str | None:
    if not ref_path.is_file():
        return None
    ref_hash = file_md5(ref_path)
    for directory in search_dirs:
        if not directory.is_dir():
            continue
        for wav in directory.glob("*.wav"):
            if file_md5(wav) == ref_hash:
                return wav.name
    return None


def resolve_prompt_text(
    config: dict,
    ref_path: Path,
    transcripts: dict[str, str],
) -> tuple[str, str | None]:
    """Return (prompt_text, source_segment_filename)."""
    voice = config.get("voice", {})
    manual = str(voice.get("prompt_text", "")).strip()
    segment = str(voice.get("reference_segment", "")).strip()

    if voice.get("auto_prompt_from_transcript", True) and segment:
        auto = transcripts.get(segment, "").strip()
        if auto:
            if manual and manual != auto:
                return auto, segment
            return auto, segment

    if voice.get("auto_prompt_from_transcript", True) and not segment:
        matched = find_segment_by_hash(
            ref_path,
            [
                project_path(config.get("paths", {}).get("dataset_dir", "dataset")) / "wavs",
                project_path(config.get("paths", {}).get("selected_dir", "samples/selected")),
            ],
        )
        if matched:
            auto = transcripts.get(matched, "").strip()
            if auto:
                return auto, matched

    return manual, segment or None


def trim_reference_edges(
    ref_path: Path,
    cache_path: Path,
    silence_threshold_db: float,
) -> Path:
    """Trim leading/trailing silence; return path to use for API."""
    audio, sample_rate = load_audio(ref_path)
    spans = split_on_silence(audio, sample_rate, silence_threshold_db, min_silence_seconds=0.25)
    if not spans:
        return ref_path
    start, end = spans[0][0], spans[-1][1]
    trimmed = audio[start:end]
    if len(trimmed) < sample_rate * 2:
        return ref_path
    if len(trimmed) >= len(audio) * 0.95:
        return ref_path
    cache_path.parent.mkdir(parents=True, exist_ok=True)
    save_audio(cache_path, trimmed, sample_rate)
    return cache_path


def aux_reference_paths(config: dict, transcripts: dict[str, str]) -> list[str]:
    voice = config.get("voice", {})
    names = voice.get("aux_reference_segments") or []
    if not names:
        return []
    search_roots = [
        project_path("dataset/wavs"),
        project_path("samples/selected"),
    ]
    paths: list[str] = []
    for name in names:
        name = str(name).strip()
        if not name:
            continue
        found = None
        for root in search_roots:
            candidate = root / name
            if candidate.is_file():
                found = candidate
                break
        if found:
            paths.append(str(found.resolve()))
    return paths


def text_overlap_warning(prompt_text: str, synthesis_text: str) -> str | None:
    if not prompt_text or not synthesis_text:
        return None
    p = prompt_text.strip()[:12]
    s = synthesis_text.strip()[:12]
    if p and s and p != s and p not in synthesis_text and s not in prompt_text:
        return (
            "Synthesis text differs from prompt_text/ref content. "
            "Zero-shot timbre may be weak; try similar topic or fine-tune."
        )
    return None


def prepare_voice_context(config: dict) -> VoiceContext:
    paths_cfg = config.get("paths", {})
    voice_cfg = config.get("voice", {})
    audio_cfg = config.get("audio", {})

    ref_path = project_path(voice_cfg.get("reference_audio", "samples/my_ref.wav"))
    transcripts_csv = project_path(paths_cfg.get("transcripts_csv", "dataset/transcripts.csv"))
    transcripts = load_transcripts(transcripts_csv)

    ctx = VoiceContext(reference_audio=ref_path, prompt_text="")

    if not ref_path.is_file():
        ctx.warnings.append(f"Reference audio missing: {display_path(ref_path)}")
        return ctx

    prompt_text, segment = resolve_prompt_text(config, ref_path, transcripts)
    ctx.prompt_text = prompt_text
    ctx.source_segment = segment

    if not prompt_text:
        ctx.warnings.append(
            "prompt_text is empty. Set voice.prompt_text or voice.reference_segment in config.yaml."
        )
    elif segment:
        expected = transcripts.get(segment, "")
        if expected and prompt_text != expected:
            ctx.warnings.append(f"prompt_text does not match transcript for {segment}")

    if voice_cfg.get("trim_ref_silence", True):
        cache = project_path("output/.cache/ref_trimmed.wav")
        trimmed = trim_reference_edges(
            ref_path,
            cache,
            float(audio_cfg.get("silence_threshold_db", -40)),
        )
        if trimmed != ref_path:
            ctx.reference_audio = trimmed
            ctx.warnings.append(f"Using trimmed reference: {display_path(trimmed)}")

    return ctx


def sync_reference_from_segment(segment_name: str, config: dict) -> VoiceContext:
    """Copy dataset/selected segment to my_ref.wav and return resolved context."""
    search_roots = [
        project_path("dataset/wavs"),
        project_path("samples/selected"),
    ]
    source = None
    for root in search_roots:
        candidate = root / segment_name
        if candidate.is_file():
            source = candidate
            break
    if source is None:
        raise SystemExit(f"Segment not found: {segment_name}")

    dest = project_path(config.get("voice", {}).get("reference_audio", "samples/my_ref.wav"))
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(source, dest)

    updated = dict(config)
    voice = dict(updated.get("voice", {}))
    voice["reference_segment"] = segment_name
    transcripts = load_transcripts(project_path("dataset/transcripts.csv"))
    voice["prompt_text"] = transcripts.get(segment_name, voice.get("prompt_text", ""))
    updated["voice"] = voice

    return prepare_voice_context(updated)
