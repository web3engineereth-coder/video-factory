#!/usr/bin/env python
from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np
import requests
import soundfile as sf
from tts_normalize import load_terms, normalize_for_tts
from tts_text import split_text_chunks
from utils_audio import display_path, load_config, project_path
from voice_ref import (
    aux_reference_paths,
    load_transcripts,
    prepare_voice_context,
    text_overlap_warning,
)


PROJECT_ROOT = Path(__file__).resolve().parents[1]


class TTSProvider:
    def synthesize(self, text: str, reference_audio: str, output_path: str) -> None:
        raise NotImplementedError


class MockTTSProvider(TTSProvider):
    def __init__(self, sample_rate: int = 44100) -> None:
        self.sample_rate = sample_rate

    def synthesize(self, text: str, reference_audio: str, output_path: str) -> None:
        duration = max(2.0, min(15.0, len(text) * 0.12))
        timeline = np.linspace(0, duration, int(self.sample_rate * duration), endpoint=False)
        envelope = np.clip(np.sin(np.pi * np.minimum(1.0, timeline / max(0.001, duration))), 0.15, 1.0)
        tone = 0.18 * np.sin(2 * np.pi * 220 * timeline) * envelope
        sf.write(output_path, tone.astype(np.float32), self.sample_rate)
        print("WARNING: MockTTS is not your voice clone. It is only for testing the pipeline.")


def build_gpt_sovits_payload(
    config: dict,
    text: str,
    reference_audio: str | Path,
    *,
    prompt_text: str | None = None,
) -> dict:
    """Build api_v2 POST /tts JSON body (field names match GPT-SoVITS api_v2.py)."""
    tts_cfg = config.get("tts", {})
    voice_cfg = config.get("voice", {})
    api_cfg = config.get("gpt_sovits_api", {})
    ref_path = str(Path(reference_audio).resolve())
    lang = str(tts_cfg.get("language", "zh"))
    prompt = (prompt_text if prompt_text is not None else str(voice_cfg.get("prompt_text", ""))).strip()

    payload = {
        "text": text,
        "text_lang": lang,
        "ref_audio_path": ref_path,
        "prompt_lang": lang,
        "prompt_text": prompt,
        "speed_factor": float(tts_cfg.get("speed", 1.0)),
        "streaming_mode": False,
        "media_type": "wav",
        "text_split_method": str(api_cfg.get("text_split_method", "cut5")),
        "temperature": float(api_cfg.get("temperature", 0.8)),
        "top_p": float(api_cfg.get("top_p", 0.85)),
        "top_k": int(api_cfg.get("top_k", 12)),
        "repetition_penalty": float(api_cfg.get("repetition_penalty", 1.35)),
        "sample_steps": int(api_cfg.get("sample_steps", 32)),
        "parallel_infer": bool(api_cfg.get("parallel_infer", False)),
    }

    if api_cfg.get("use_aux_reference", False):
        aux = aux_reference_paths(config, load_transcripts(project_path("dataset/transcripts.csv")))
        if aux:
            payload["aux_ref_audio_paths"] = aux

    seed = api_cfg.get("seed")
    if seed is not None:
        payload["seed"] = int(seed)

    return payload


def has_trained_weights(model_dir: Path) -> bool:
    if not model_dir.is_dir():
        return False
    for path in model_dir.rglob("*"):
        if path.suffix.lower() in {".pth", ".ckpt", ".pt"} and path.stat().st_size > 1024:
            return True
    return False


class GptSoVitsApiProvider(TTSProvider):
    def __init__(self, config: dict, voice_ctx) -> None:
        self.config = config
        self.tts_config = config.get("tts", {})
        self.provider_config = config.get("gpt_sovits", {})
        self.api_url = str(self.provider_config.get("api_url", "http://127.0.0.1:9880/tts"))
        self.model_dir = project_path(self.provider_config.get("output_model_dir", "models/gpt_sovits_my_voice"))
        self.voice_ctx = voice_ctx

    def synthesize(
        self,
        text: str,
        reference_audio: str,
        output_path: str,
        *,
        debug: bool = False,
    ) -> None:
        payload = build_gpt_sovits_payload(
            self.config,
            text,
            reference_audio,
            prompt_text=self.voice_ctx.prompt_text,
        )
        if debug:
            print("DEBUG GPT-SoVITS API payload:")
            print(f"  ref_audio_path: {payload['ref_audio_path']}")
            print(f"  prompt_text: {payload['prompt_text']}")
            print(f"  prompt_lang: {payload['prompt_lang']}")
            print(f"  text_lang: {payload['text_lang']}")
            print(f"  text: {payload['text']}")
            if payload.get("aux_ref_audio_paths"):
                print(f"  aux_ref_audio_paths: {payload['aux_ref_audio_paths']}")
            print(f"  temperature: {payload.get('temperature')}")
            print(f"  api_url: {self.api_url}")
        if has_trained_weights(self.model_dir):
            print(f"OK: using trained weights in {display_path(self.model_dir)}")
        try:
            response = requests.post(self.api_url, json=payload, timeout=300)
            response.raise_for_status()
        except requests.ConnectionError as exc:
            raise RuntimeError(
                "GPT-SoVITS API is not running.\n"
                "Start it from GPT-SoVITS directory:\n"
                "  cd ../GPT-SoVITS\n"
                "  export NLTK_DATA=\"$(pwd)/nltk_data\"\n"
                "  .venv/bin/python api_v2.py -a 127.0.0.1 -p 9880\n"
                f"Then retry. Configured URL: {self.api_url}"
            ) from exc
        except requests.RequestException as exc:
            detail = ""
            if hasattr(exc, "response") and exc.response is not None:
                detail = f"\nAPI response: {exc.response.text[:500]}"
            raise RuntimeError(
                f"GPT-SoVITS API request failed ({self.api_url}).{detail}"
            ) from exc
        if not response.content:
            raise RuntimeError("GPT-SoVITS API returned an empty response.")
        content_type = response.headers.get("content-type", "")
        if "json" in content_type:
            raise RuntimeError(f"GPT-SoVITS API error: {response.text[:500]}")
        Path(output_path).write_bytes(response.content)


class GptSoVitsLocalProvider(TTSProvider):
    def __init__(self, config: dict) -> None:
        self.provider_config = config.get("gpt_sovits", {})
        self.output_model_dir = project_path(self.provider_config.get("output_model_dir", "models/gpt_sovits_my_voice"))

    def synthesize(self, text: str, reference_audio: str, output_path: str) -> None:
        raise RuntimeError(
            "Local GPT-SoVITS inference is reserved but not wired yet. Please point this provider at your current GPT-SoVITS local inference command."
        )


class OpenVoiceProvider(TTSProvider):
    def __init__(self, config: dict) -> None:
        self.provider_config = config.get("openvoice", {})

    def synthesize(self, text: str, reference_audio: str, output_path: str) -> None:
        raise RuntimeError(
            "OpenVoice provider is reserved but not wired yet. Please install OpenVoice separately and extend this provider."
        )


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Generate voice.wav from text using your own voice reference or trained model.")
    parser.add_argument("--text", help="Path to input text file.")
    parser.add_argument("--output", help="Path to output wav file.")
    parser.add_argument(
        "--provider",
        choices=["mock", "gpt_sovits_api", "gpt_sovits_local", "openvoice"],
        help="TTS provider.",
    )
    parser.add_argument("--config", default="config.yaml", help="Config file path.")
    parser.add_argument(
        "--auto-split",
        action="store_true",
        help="Force split by sentence/newline and merge segments.",
    )
    parser.add_argument(
        "--no-split",
        action="store_true",
        help="Disable auto split even for long text.",
    )
    parser.add_argument(
        "--max-chunk-chars",
        type=int,
        default=None,
        help="Max characters per API call when splitting (default from config).",
    )
    parser.add_argument(
        "--debug",
        action="store_true",
        help="Print ref_audio_path and prompt_text sent to GPT-SoVITS API.",
    )
    parser.add_argument(
        "--normalize-tts",
        action="store_true",
        help="Apply config/tts_terms.json before synthesis (YOLO->悠喽, etc.).",
    )
    parser.add_argument(
        "--tts-terms",
        default=None,
        help="Optional path to tts_terms.json (default: config/tts_terms.json).",
    )
    return parser.parse_args()


def read_text_file(path: Path) -> str:
    if not path.exists():
        raise SystemExit(f"Text file not found: {path}")
    text = path.read_text(encoding="utf-8").strip()
    if not text:
        raise SystemExit("Input text is empty.")
    return text


def ensure_wav_extension(path: Path) -> None:
    if path.suffix.lower() != ".wav":
        raise SystemExit(f"Output must be a .wav file: {path}")


def choose_provider(name: str, config: dict, voice_ctx) -> TTSProvider:
    if name == "mock":
        sample_rate = int(config.get("tts", {}).get("output_sample_rate", 44100))
        return MockTTSProvider(sample_rate=sample_rate)
    if name == "gpt_sovits_api":
        return GptSoVitsApiProvider(config, voice_ctx)
    if name == "gpt_sovits_local":
        return GptSoVitsLocalProvider(config)
    if name == "openvoice":
        return OpenVoiceProvider(config)
    raise SystemExit(f"Unsupported provider: {name}")


def should_auto_split(text: str, config: dict, args: argparse.Namespace) -> bool:
    if args.no_split:
        return False
    if args.auto_split:
        return True
    tts_cfg = config.get("tts", {})
    if not tts_cfg.get("auto_split", True):
        return False
    max_chars = int(args.max_chunk_chars or tts_cfg.get("max_chunk_chars", 120))
    return len(text.strip()) > max_chars


def merge_wav_files(paths: list[Path], output_path: Path, sample_rate: int, gap_seconds: float) -> None:
    if not paths:
        raise RuntimeError("No segment wav files to merge.")
    gap = np.zeros(int(sample_rate * gap_seconds), dtype=np.float32) if gap_seconds > 0 else None
    parts: list[np.ndarray] = []
    for idx, path in enumerate(paths):
        data, rate = sf.read(path, always_2d=False)
        if getattr(data, "ndim", 1) > 1:
            data = np.mean(data, axis=1)
        if rate != sample_rate:
            duration = len(data) / float(rate)
            timeline_old = np.linspace(0, duration, len(data), endpoint=False)
            timeline_new = np.linspace(0, duration, int(duration * sample_rate), endpoint=False)
            data = np.interp(timeline_new, timeline_old, data)
        parts.append(np.asarray(data, dtype=np.float32))
        if gap is not None and idx < len(paths) - 1:
            parts.append(gap)
    merged = np.concatenate(parts) if parts else np.zeros(0, dtype=np.float32)
    sf.write(output_path, merged, sample_rate)


def synthesize_with_split(
    provider: TTSProvider,
    text: str,
    reference_audio: Path,
    output_path: Path,
    config: dict,
    args: argparse.Namespace,
) -> None:
    tts_cfg = config.get("tts", {})
    max_chars = int(args.max_chunk_chars or tts_cfg.get("max_chunk_chars", 120))
    gap_seconds = float(tts_cfg.get("segment_gap_seconds", 0.25))
    sample_rate = int(tts_cfg.get("output_sample_rate", 44100))
    chunks = split_text_chunks(text, max_chars=max_chars)
    print(f"OK: split into {len(chunks)} segment(s) (max {max_chars} chars each)")

    segments_dir = output_path.parent / "segments"
    segments_dir.mkdir(parents=True, exist_ok=True)
    segment_paths: list[Path] = []

    for idx, chunk in enumerate(chunks, start=1):
        seg_path = segments_dir / f"seg_{idx:03d}.wav"
        print(f"  [{idx}/{len(chunks)}] {chunk[:40]}{'...' if len(chunk) > 40 else ''}")
        kwargs = {}
        if isinstance(provider, GptSoVitsApiProvider):
            kwargs["debug"] = getattr(args, "debug", False)
        provider.synthesize(
            text=chunk,
            reference_audio=str(reference_audio.resolve()),
            output_path=str(seg_path),
            **kwargs,
        )
        normalize_output_wav(seg_path, sample_rate)
        segment_paths.append(seg_path)

    merge_wav_files(segment_paths, output_path, sample_rate, gap_seconds)
    duration = sf.info(str(output_path)).duration
    print(f"OK: merged {len(chunks)} segment(s) -> {display_path(output_path)} ({duration:.2f}s)")


def normalize_output_wav(path: Path, sample_rate: int) -> None:
    data, source_rate = sf.read(path, always_2d=False)
    if getattr(data, "ndim", 1) > 1:
        data = np.mean(data, axis=1)
    if source_rate != sample_rate:
        duration = len(data) / float(source_rate)
        timeline_old = np.linspace(0, duration, len(data), endpoint=False)
        timeline_new = np.linspace(0, duration, int(duration * sample_rate), endpoint=False)
        data = np.interp(timeline_new, timeline_old, data)
    sf.write(path, np.asarray(data, dtype=np.float32), sample_rate)


def main() -> None:
    args = parse_args()
    config = load_config(args.config)

    default_paths = config.get("paths", {})
    text_path = project_path(args.text or default_paths.get("input_text", "input/script.txt"))
    output_path = project_path(args.output or default_paths.get("output_audio", "output/voice.wav"))
    provider_name = args.provider or str(config.get("tts", {}).get("provider", "gpt_sovits_api"))

    text = read_text_file(text_path)
    if args.normalize_tts:
        terms_path = Path(args.tts_terms) if args.tts_terms else None
        terms = load_terms(terms_path.resolve() if terms_path else None)
        text = normalize_for_tts(text, terms)
        print("OK: TTS text normalized (tts_terms.json)")
    voice_ctx = prepare_voice_context(config)
    reference_audio = voice_ctx.reference_audio

    for warning in voice_ctx.warnings:
        print(f"WARNING: {warning}")

    if not reference_audio.exists():
        raise SystemExit(
            f"Reference audio not found: {reference_audio}\n"
            "Run: uv run python scripts/sync_reference.py --segment raw_seg_0001.wav"
        )

    if voice_ctx.source_segment:
        print(f"OK: reference segment {voice_ctx.source_segment}")
    print(f"OK: reference audio {display_path(reference_audio)}")
    if voice_ctx.prompt_text:
        print(f"OK: prompt_text ({len(voice_ctx.prompt_text)} chars)")

    overlap = text_overlap_warning(voice_ctx.prompt_text, text)
    if overlap:
        print(f"WARNING: {overlap}")

    model_dir = project_path(config.get("gpt_sovits", {}).get("output_model_dir", "models/gpt_sovits_my_voice"))
    if has_trained_weights(model_dir):
        print(f"OK: trained weights found in {display_path(model_dir)}")
    else:
        print("OK: zero-shot mode (pretrained model + your reference audio)")

    ensure_wav_extension(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    provider = choose_provider(provider_name, config, voice_ctx)
    if provider_name == "mock":
        print("WARNING: provider=mock is for pipeline testing only, not your cloned voice.")

    try:
        if should_auto_split(text, config, args):
            synthesize_with_split(provider, text, reference_audio, output_path, config, args)
        else:
            kwargs = {}
            if isinstance(provider, GptSoVitsApiProvider):
                kwargs["debug"] = args.debug
            provider.synthesize(
                text=text,
                reference_audio=str(reference_audio.resolve()),
                output_path=str(output_path),
                **kwargs,
            )
            sample_rate = int(config.get("tts", {}).get("output_sample_rate", 44100))
            normalize_output_wav(output_path, sample_rate)
            duration = sf.info(str(output_path)).duration
            print(f"OK generated voice: {display_path(output_path)} ({duration:.2f}s)")
    except RuntimeError as exc:
        raise SystemExit(str(exc)) from exc


if __name__ == "__main__":
    main()
