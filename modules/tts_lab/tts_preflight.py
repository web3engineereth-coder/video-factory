from __future__ import annotations

import argparse
import json
from datetime import datetime
from pathlib import Path
from typing import Any

from modules.pipeline.external_service_guard import check_service
from modules.pipeline.path_resolver import ensure_dir, get_project_root

from .tts_config import load_tts_config


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Run TTS preflight before invoking external GPT-SoVITS.")
    subparsers = parser.add_subparsers(dest="command", required=True)
    check_parser = subparsers.add_parser("check", help="Check one episode for TTS readiness.")
    check_parser.add_argument("--project", required=True)
    check_parser.add_argument("--episode", required=True)
    check_parser.add_argument("--script", default=None)
    return parser.parse_args(argv)


def resolve_script_path(project: str, episode: str, script: str | None) -> Path:
    if script:
        raw = Path(script)
        return raw if raw.is_absolute() else get_project_root() / script
    return get_project_root() / "projects" / project / "episodes" / episode / "script.md"


def normalize_script(text: str) -> str:
    return "\n".join(line.rstrip() for line in text.splitlines() if line.strip())


def out_dir() -> Path:
    return ensure_dir(get_project_root() / "storage" / "runs" / "tts_preflight_latest")


def build_report(path: Path, payload: dict[str, Any]) -> None:
    lines = [
        "# TTS Preflight Report",
        "",
        f"- project: `{payload.get('project', '')}`",
        f"- episode: `{payload.get('episode', '')}`",
        f"- script_path: `{payload.get('script_path', '')}`",
        f"- script_exists: `{payload.get('script_exists', False)}`",
        f"- script_non_empty: `{payload.get('script_non_empty', False)}`",
        f"- tts_pipeline_exists: `{payload.get('tts_pipeline_exists', False)}`",
        f"- forbidden_keywords_found: `{payload.get('forbidden_keywords_found', [])}`",
        f"- gpt_sovits_reachable: `{payload.get('gpt_sovits_reachable', False)}`",
        f"- success: `{'yes' if payload.get('success') else 'no'}`",
        f"- failure_reason: {payload.get('failure_reason', '') or '(none)'}",
    ]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def run_preflight(project: str, episode: str, script: str | None = None) -> tuple[dict[str, Any], int]:
    script_path = resolve_script_path(project, episode, script)
    script_exists = script_path.is_file()
    text = normalize_script(script_path.read_text(encoding="utf-8")) if script_exists else ""
    script_non_empty = bool(text)
    tts_config_path = get_project_root() / "configs" / "tts_pipeline.yaml"
    tts_pipeline_exists = tts_config_path.is_file()
    cfg = load_tts_config() if tts_pipeline_exists else None
    forbidden = cfg.forbidden_keywords if cfg else []
    lower_text = text.lower()
    forbidden_found = [word for word in forbidden if word in lower_text]
    service_payload, service_code = check_service("gpt_sovits", emit=False)
    success = script_exists and script_non_empty and tts_pipeline_exists and not forbidden_found and service_code == 0
    failure_reasons = []
    if not script_exists:
        failure_reasons.append("script.md missing")
    if script_exists and not script_non_empty:
        failure_reasons.append("script.md empty")
    if not tts_pipeline_exists:
        failure_reasons.append("tts_pipeline.yaml missing")
    if forbidden_found:
        failure_reasons.append(f"forbidden keywords found: {forbidden_found}")
    if service_code != 0:
        failure_reasons.append(f"external service unavailable: {service_payload.get('failure_reason', '')}")
    payload = {
        "project": project,
        "episode": episode,
        "script_path": str(script_path),
        "script_exists": script_exists,
        "script_non_empty": script_non_empty,
        "tts_pipeline_exists": tts_pipeline_exists,
        "forbidden_keywords_found": forbidden_found,
        "gpt_sovits_reachable": bool(service_payload.get("reachable", False)),
        "service_check_report": str(get_project_root() / "storage" / "runs" / "service_check_latest" / "service_check_report.md"),
        "check_time": datetime.now().isoformat(),
        "success": success,
        "failure_reason": "; ".join(failure_reasons),
    }
    latest = out_dir()
    (latest / "tts_preflight.json").write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    build_report(latest / "tts_preflight_report.md", payload)
    print(json.dumps(payload, ensure_ascii=False, indent=2))
    return payload, 0 if success else 1


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    if args.command != "check":
        raise SystemExit(f"Unsupported command: {args.command}")
    _, code = run_preflight(args.project, args.episode, args.script)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
