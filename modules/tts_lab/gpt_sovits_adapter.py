from __future__ import annotations

import json
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path

from .tts_config import TtsConfig, load_voice_lab_config, resolve_voice_lab_path


@dataclass(frozen=True)
class GptSovitsContext:
    api_url: str
    reference_audio: Path
    prompt_text: str
    language: str
    speed: float
    text_split_method: str
    temperature: float
    top_p: float
    top_k: int
    repetition_penalty: float
    sample_steps: int
    parallel_infer: bool
    seed: int | None


def load_gpt_sovits_context(config: TtsConfig) -> GptSovitsContext:
    voice_lab = load_voice_lab_config()
    voice = voice_lab.get("voice", {})
    tts = voice_lab.get("tts", {})
    api = voice_lab.get("gpt_sovits_api", {})
    gpt = voice_lab.get("gpt_sovits", {})
    reference_audio = resolve_voice_lab_path(str(voice.get("reference_audio", "samples/my_ref.wav")))
    prompt_text = str(voice.get("prompt_text", "")).strip()
    api_url = str(gpt.get("api_url", f"{config.api_base_url}/tts"))
    return GptSovitsContext(
        api_url=api_url,
        reference_audio=reference_audio,
        prompt_text=prompt_text,
        language=str(tts.get("language", "zh")),
        speed=float(tts.get("speed", 1.0)),
        text_split_method=str(api.get("text_split_method", "cut5")),
        temperature=float(api.get("temperature", 0.8)),
        top_p=float(api.get("top_p", 0.85)),
        top_k=int(api.get("top_k", 12)),
        repetition_penalty=float(api.get("repetition_penalty", 1.35)),
        sample_steps=int(api.get("sample_steps", 32)),
        parallel_infer=bool(api.get("parallel_infer", False)),
        seed=int(api.get("seed")) if api.get("seed") is not None else None,
    )


def build_payload(text: str, ctx: GptSovitsContext) -> dict:
    payload = {
        "text": text,
        "text_lang": ctx.language,
        "ref_audio_path": str(ctx.reference_audio.resolve()),
        "prompt_lang": ctx.language,
        "prompt_text": ctx.prompt_text,
        "speed_factor": ctx.speed,
        "streaming_mode": False,
        "media_type": "wav",
        "text_split_method": ctx.text_split_method,
        "temperature": ctx.temperature,
        "top_p": ctx.top_p,
        "top_k": ctx.top_k,
        "repetition_penalty": ctx.repetition_penalty,
        "sample_steps": ctx.sample_steps,
        "parallel_infer": ctx.parallel_infer,
    }
    if ctx.seed is not None:
        payload["seed"] = ctx.seed
    return payload


def probe_api(ctx: GptSovitsContext) -> tuple[bool, str]:
    request = urllib.request.Request(ctx.api_url, method="GET")
    try:
        with urllib.request.urlopen(request, timeout=3) as response:
            return True, f"HTTP {response.status}"
    except urllib.error.HTTPError as exc:
        return True, f"HTTP {exc.code}"
    except Exception as exc:
        return False, repr(exc)


def synthesize_to_wav(text: str, output_path: Path, config: TtsConfig) -> dict:
    ctx = load_gpt_sovits_context(config)
    if not ctx.reference_audio.is_file():
        raise RuntimeError(f"Reference audio missing: {ctx.reference_audio}")
    payload = build_payload(text, ctx)
    data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    request = urllib.request.Request(
        ctx.api_url,
        data=data,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=300) as response:
            content_type = response.headers.get_content_type()
            body = response.read()
            if not body:
                raise RuntimeError("GPT-SoVITS API returned empty audio content.")
            if "json" in content_type:
                raise RuntimeError(body.decode("utf-8", errors="ignore")[:500])
            output_path.write_bytes(body)
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="ignore")[:500]
        raise RuntimeError(f"GPT-SoVITS API request failed ({ctx.api_url}): HTTP {exc.code} {detail}") from exc
    except urllib.error.URLError as exc:
        raise RuntimeError(
            "GPT-SoVITS API is not reachable. Start the external service and retry.\n"
            f"Configured URL: {ctx.api_url}\n"
            f"Reason: {exc.reason!r}"
        ) from exc
    return {
        "api_url": ctx.api_url,
        "reference_audio": str(ctx.reference_audio),
        "prompt_text": ctx.prompt_text,
        "payload_preview": payload,
    }
