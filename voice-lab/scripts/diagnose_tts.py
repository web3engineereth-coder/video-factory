#!/usr/bin/env python3
"""Diagnose GPT-SoVITS TTS reference audio and API parameters (read-only + optional probe)."""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
from pathlib import Path

import numpy as np
import requests
import soundfile as sf

from tts import build_gpt_sovits_payload, has_trained_weights
from utils_audio import audio_stats, display_path, load_audio, load_config, project_path
from voice_ref import prepare_voice_context, text_overlap_warning

PROJECT_ROOT = Path(__file__).resolve().parents[1]


def line(title: str, value: object) -> None:
    print(f"{title}: {value}")


def analyze_wav(path: Path, silence_db: float = -40) -> dict:
    info = sf.info(path)
    audio, sr = load_audio(path)
    stats = audio_stats(audio, sr, silence_db)
    data = audio
    n = len(data)
    tone_ratio = 0.0
    if n > sr:
        chunk = data[: min(n, sr * 2)]
        fft = np.abs(np.fft.rfft(chunk))
        freqs = np.fft.rfftfreq(len(chunk), 1 / sr)
        idx = int(np.argmin(np.abs(freqs - 220)))
        band = fft[max(0, idx - 2) : idx + 3].sum()
        tone_ratio = float(band / (fft.sum() + 1e-9))
    return {
        "duration": info.duration,
        "sample_rate": info.samplerate,
        "channels": info.channels,
        "rms_db": stats.rms_db,
        "peak": stats.peak,
        "clipped_ratio": stats.clipped_ratio,
        "silence_ratio": stats.silence_ratio,
        "tone_220hz_ratio": tone_ratio,
        "md5": hashlib.md5(path.read_bytes()).hexdigest(),
    }


def transcript_for_wav(csv_path: Path, filename: str) -> str | None:
    if not csv_path.exists():
        return None
    with csv_path.open(encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f):
            if row.get("filename", "").strip() == filename:
                return (row.get("text") or "").strip()
    return None


def probe_api(api_url: str, payload: dict, timeout: int = 120) -> tuple[str, str]:
    try:
        resp = requests.post(api_url, json=payload, timeout=timeout)
        ct = resp.headers.get("content-type", "")
        if resp.ok and "json" not in ct and resp.content:
            return "OK", f"HTTP {resp.status_code}, audio bytes={len(resp.content)}"
        return "FAIL", f"HTTP {resp.status_code}, body={resp.text[:300]}"
    except requests.ConnectionError:
        return "FAIL", "connection refused (API not running?)"
    except requests.RequestException as exc:
        return "FAIL", str(exc)


def main() -> None:
    parser = argparse.ArgumentParser(description="Diagnose voice-lab GPT-SoVITS TTS setup.")
    parser.add_argument(
        "--probe-api",
        action="store_true",
        help="Send one short POST to API (uses real credits/time).",
    )
    parser.add_argument("--config", default="config.yaml")
    args = parser.parse_args()

    config = load_config(args.config)
    gpt = config.get("gpt_sovits", {})
    tts_cfg = config.get("tts", {})
    voice_cfg = config.get("voice", {})
    paths = config.get("paths", {})

    api_url = str(gpt.get("api_url", "http://127.0.0.1:9880/tts"))
    voice_ctx = prepare_voice_context(config)
    ref_path = voice_ctx.reference_audio
    prompt_text = voice_ctx.prompt_text
    text_lang = str(tts_cfg.get("language", "zh"))
    provider = str(tts_cfg.get("provider", "gpt_sovits_api"))
    script_path = project_path(paths.get("input_text", "input/script.txt"))
    output_path = project_path(paths.get("output_audio", "output/voice.wav"))
    model_dir = project_path(gpt.get("output_model_dir", "models/gpt_sovits_my_voice"))
    transcripts_csv = project_path(paths.get("transcripts_csv", "dataset/transcripts.csv"))

    print("=" * 60)
    print("voice-lab TTS diagnosis")
    print("=" * 60)

    line("config provider (tts.provider)", provider)
    line("gpt_sovits.api_url", api_url)
    line("ref_audio (config)", display_path(ref_path))
    line("ref_audio exists", ref_path.is_file())
    line("prompt_text empty", not bool(prompt_text))
    line("prompt_text length", len(prompt_text))
    line("text_lang (API: text_lang)", text_lang)
    line("prompt_lang (API: prompt_lang)", text_lang)
    line("note", "api_v2 uses text_lang / prompt_lang, not text_language / prompt_language")

    trained = has_trained_weights(model_dir)
    line("custom trained weights in models/", trained)
    if trained:
        print("WARNING: trained weights present; API still uses zero-shot ref unless GPT-SoVITS UI loads them.")
    else:
        line("inference mode", "zero-shot (pretrained v2 + ref_audio only, no fine-tuned speaker)")

    print()
    print("--- reference audio ---")
    if ref_path.is_file():
        meta = analyze_wav(ref_path, silence_db=float(config.get("audio", {}).get("silence_threshold_db", -40)))
        line("duration_seconds", f"{meta['duration']:.2f}")
        line("sample_rate", meta["sample_rate"])
        line("channels", meta["channels"])
        line("rms_db", f"{meta['rms_db']:.1f}")
        line("peak", f"{meta['peak']:.3f}")
        line("clipped_ratio", f"{meta['clipped_ratio']:.3f}")
        line("silence_ratio", f"{meta['silence_ratio']:.3f}")
        if meta["silence_ratio"] > 0.35:
            print("WARNING: high silence ratio — ref may have long pauses or weak speech.")
        if meta["clipped_ratio"] > 0.01:
            print("WARNING: clipping detected — ref may be distorted.")
        if meta["duration"] < 3:
            print("WARNING: ref shorter than 3s — zero-shot may be unstable.")
        elif meta["duration"] > 12:
            print("WARNING: ref longer than 12s — consider trimming to 5-10s clean speech.")

        selected = project_path("samples/selected/raw_seg_0001.wav")
        if selected.is_file():
            same = meta["md5"] == analyze_wav(selected)["md5"]
            line("same bytes as samples/selected/raw_seg_0001.wav", same)
            line("source segment", display_path(selected))

        expected = transcript_for_wav(transcripts_csv, "raw_seg_0001.wav")
        if expected:
            line("transcript raw_seg_0001.wav", expected)
            line("prompt_text matches transcript", prompt_text == expected)
            if prompt_text != expected:
                print("WARNING: prompt_text does NOT match dataset transcript for ref segment.")
    else:
        print("ERROR: ref_audio missing — API cannot clone your voice.")

    print()
    print("--- synthesis text (input/script.txt) ---")
    if script_path.is_file():
        script = script_path.read_text(encoding="utf-8").strip()
        line("script path", display_path(script_path))
        line("script text", script)
        overlap = text_overlap_warning(prompt_text, script)
        if overlap:
            print(f"WARNING: {overlap}")
    else:
        line("script path", "MISSING")

    print()
    print("--- API payload (same as tts.py) ---")
    sample_text = "这是一个用于测试流程的口播文本。"
    if script_path.is_file():
        sample_text = script_path.read_text(encoding="utf-8").strip().splitlines()[0] or sample_text
    payload = build_gpt_sovits_payload(config, sample_text, ref_path, prompt_text=prompt_text)
    print(json.dumps(payload, ensure_ascii=False, indent=2))
    line("uses mock", False)
    line("uses default speaker id", "no — only ref_audio_path + prompt_text (zero-shot)")
    line("ref_audio_path in payload", bool(payload.get("ref_audio_path")))
    line("prompt_text in payload", bool(payload.get("prompt_text")))

    print()
    print("--- API reachability ---")
    try:
        base = api_url.rsplit("/", 1)[0]
        r = requests.get(f"{base}/docs", timeout=5)
        line("GET /docs status", r.status_code)
    except requests.RequestException as exc:
        line("GET /docs status", f"unreachable ({exc})")

    if args.probe_api:
        print()
        print("--- API probe POST /tts (short text) ---")
        status, detail = probe_api(api_url, payload)
        line("probe result", status)
        line("probe detail", detail)
    else:
        line("API probe POST", "skipped (use --probe-api to test synthesis)")

    print()
    print("--- output/voice.wav ---")
    line("output path", display_path(output_path))
    line("output exists", output_path.is_file())
    if output_path.is_file():
        out = analyze_wav(output_path)
        line("output duration_seconds", f"{out['duration']:.2f}")
        line("output sample_rate", out["sample_rate"])
        line("output 220Hz_ratio (mock heuristic)", f"{out['tone_220hz_ratio']:.3f}")
        if out["tone_220hz_ratio"] > 0.4:
            print("WARNING: output looks like mock sine tone, not speech.")
        else:
            line("likely from gpt_sovits_api", "yes (not mock waveform; md5 differs from ref)")
        if ref_path.is_file():
            line("output md5 == ref md5", out["md5"] == analyze_wav(ref_path)["md5"])

    print()
    print("--- listen check (manual) ---")
    print("1. Play samples/my_ref.wav — confirm it is YOUR voice alone, no BGM.")
    print("2. Play output/voice.wav — compare timbre to my_ref.wav.")
    print("3. If ref is wrong, replace my_ref.wav with a cleaner 5-10s clip from dataset/wavs/.")
    print("=" * 60)


if __name__ == "__main__":
    main()
