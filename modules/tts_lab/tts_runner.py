from __future__ import annotations

import argparse
import json
import shutil
from datetime import datetime
from pathlib import Path
from typing import Any

from modules.pipeline.asset_registry import load_episode_assets, save_episode_assets
from modules.pipeline.path_resolver import ensure_dir, get_project_root
from modules.pipeline.run_manager import create_run
from modules.pipeline.workflow_state import read_json, write_json

from .gpt_sovits_adapter import load_gpt_sovits_context, synthesize_to_wav
from .tts_checker import build_tts_check_report
from .tts_config import load_tts_config
from .tts_preflight import run_preflight


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Generate standardized TTS run outputs.")
    subparsers = parser.add_subparsers(dest="command", required=True)
    run_parser = subparsers.add_parser("run", help="Run one TTS task.")
    run_parser.add_argument("--project", required=True)
    run_parser.add_argument("--episode", required=True)
    run_parser.add_argument("--script", required=True)
    return parser.parse_args(argv)


def resolve_path(value: str) -> Path:
    raw = Path(value)
    return raw if raw.is_absolute() else get_project_root() / value


def append_log(log_path: Path, message: str) -> None:
    with log_path.open("a", encoding="utf-8") as handle:
        handle.write(message.rstrip() + "\n")


def read_script_text(path: Path) -> str:
    text = path.read_text(encoding="utf-8").strip()
    return "\n".join(line.rstrip() for line in text.splitlines() if line.strip())


def normalize_tts_text(script_text: str) -> str:
    text = script_text.replace("YOLO person", "模型 person")
    text = text.replace("YOLO", "原版模型")
    return text


def copy_to_library_dir(run_id: str, project: str, episode: str, artifacts_dir: Path) -> Path:
    target_dir = ensure_dir(get_project_root() / "storage" / "library" / "generated" / "tts" / project / episode / run_id)
    for name in ["voiceover.wav", "voiceover.txt", "tts_manifest.json", "tts_check_report.md"]:
        source = artifacts_dir / name
        target = target_dir / name
        shutil.copy2(source, target)
    return target_dir


def update_episode_assets(project: str, episode: str, *, run_id: str, script_path: Path, library_dir: Path) -> None:
    payload = load_episode_assets(project, episode)
    selected_assets = payload.get("selected_assets")
    if not isinstance(selected_assets, list):
        selected_assets = []
    mapping = {str(item.get("key", "")): item for item in selected_assets if isinstance(item, dict)}
    entries = [
        {
            "key": "voiceover_audio",
            "type": "tts_audio",
            "path": str(library_dir / "voiceover.wav"),
            "source_run_id": run_id,
            "description": f"{episode} TTS 口播音频",
            "status": "selected",
        },
        {
            "key": "voiceover_script",
            "type": "script",
            "path": str(script_path),
            "source_run_id": run_id,
            "status": "selected",
        },
        {
            "key": "tts_manifest",
            "type": "report",
            "path": str(library_dir / "tts_manifest.json"),
            "source_run_id": run_id,
            "status": "selected",
        },
    ]
    for entry in entries:
        mapping[entry["key"]] = entry
    payload["selected_assets"] = list(mapping.values())
    save_episode_assets(project, episode, payload)


def build_tts_report(
    path: Path,
    *,
    run_id: str,
    project: str,
    episode: str,
    script_path: Path,
    api_url: str,
    success: bool,
    failure_reason: str | None,
    outputs: dict[str, Any],
) -> None:
    lines = [
        "# TTS Report",
        "",
        f"- run_id: `{run_id}`",
        f"- project: `{project}`",
        f"- episode: `{episode}`",
        f"- script: `{script_path}`",
        f"- api_url: `{api_url}`",
        "",
        "## Outputs",
        "",
    ]
    for key, value in outputs.items():
        lines.append(f"- `{key}`: `{value}`")
    lines.extend(["", "## Result", "", f"- success: `{'yes' if success else 'no'}`"])
    if failure_reason:
        lines.append(f"- failure_reason: {failure_reason}")
    lines.append("- next_action: Only downstream from standardized voiceover assets after check report passes.")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def run_tts(args: argparse.Namespace) -> int:
    config = load_tts_config()
    script_path = resolve_path(args.script)
    if not script_path.is_file():
        raise SystemExit(f"Script not found: {script_path}")

    context = create_run(args.project, args.episode, "tts_narration", "tts")
    run_dir = context.run_dir
    artifacts_dir = ensure_dir(run_dir / "artifacts" / "tts")
    reports_dir = ensure_dir(run_dir / "reports")
    log_path = run_dir / "log.txt"
    report_path = reports_dir / "tts_report.md"

    raw_script = read_script_text(script_path)
    tts_text = normalize_tts_text(raw_script)
    voiceover_wav = artifacts_dir / "voiceover.wav"
    voiceover_txt = artifacts_dir / "voiceover.txt"
    tts_manifest_path = artifacts_dir / "tts_manifest.json"
    tts_check_path = artifacts_dir / "tts_check_report.md"

    inputs_payload = {
        "project": args.project,
        "episode": args.episode,
        "script": str(script_path),
        "script_text": raw_script,
        "tts_text": tts_text,
    }
    write_json(run_dir / "inputs.json", inputs_payload)
    manifest = read_json(run_dir / "manifest.json", {})
    manifest["inputs"] = inputs_payload
    manifest["status"] = "running"
    write_json(run_dir / "manifest.json", manifest)

    ctx = load_gpt_sovits_context(config)
    preflight_payload, preflight_code = run_preflight(args.project, args.episode, str(script_path))
    append_log(log_path, f"tts_preflight: success={preflight_code == 0} reason={preflight_payload.get('failure_reason', '')}")

    outputs: dict[str, Any] = {}
    success = False
    failure_reason: str | None = None

    try:
        if preflight_code != 0:
            raise RuntimeError(f"TTS preflight failed: {preflight_payload.get('failure_reason', '')}")
        voiceover_txt.write_text(tts_text + "\n", encoding="utf-8")
        synth_info = synthesize_to_wav(tts_text, voiceover_wav, config)
        check_info = build_tts_check_report(
            tts_check_path,
            voiceover_wav=voiceover_wav,
            voiceover_txt=voiceover_txt,
            expected_text=tts_text,
            forbidden_keywords=config.forbidden_keywords,
        )
        if not check_info["success"]:
            raise RuntimeError("tts_checker failed")

        tts_manifest = {
            "run_id": context.run_id,
            "project": args.project,
            "episode": args.episode,
            "engine": config.engine,
            "promoted_at": datetime.now().isoformat(),
            "script": str(script_path),
            "tts_text": tts_text,
            "api_url": synth_info["api_url"],
            "reference_audio": synth_info["reference_audio"],
            "output_files": {
                "voiceover_wav": str(voiceover_wav),
                "voiceover_txt": str(voiceover_txt),
                "tts_check_report": str(tts_check_path),
            },
        }
        write_json(tts_manifest_path, tts_manifest)
        library_dir = copy_to_library_dir(context.run_id, args.project, args.episode, artifacts_dir)
        update_episode_assets(args.project, args.episode, run_id=context.run_id, script_path=script_path, library_dir=library_dir)
        outputs = {
            "voiceover_wav": str(voiceover_wav),
            "voiceover_txt": str(voiceover_txt),
            "tts_manifest": str(tts_manifest_path),
            "tts_check_report": str(tts_check_path),
            "library_dir": str(library_dir),
            "promoted_voiceover_wav": str(library_dir / "voiceover.wav"),
            "promoted_tts_manifest": str(library_dir / "tts_manifest.json"),
        }
        success = True
    except Exception as exc:
        failure_reason = str(exc)
        append_log(log_path, failure_reason)
        outputs = {
            "voiceover_wav": str(voiceover_wav),
            "voiceover_txt": str(voiceover_txt),
            "tts_manifest": str(tts_manifest_path),
            "tts_check_report": str(tts_check_path),
            "tts_preflight_report": str(get_project_root() / "storage" / "runs" / "tts_preflight_latest" / "tts_preflight_report.md"),
        }

    write_json(run_dir / "outputs.json", outputs)
    build_tts_report(
        report_path,
        run_id=context.run_id,
        project=args.project,
        episode=args.episode,
        script_path=script_path,
        api_url=ctx.api_url,
        success=success,
        failure_reason=failure_reason,
        outputs=outputs,
    )
    manifest = read_json(run_dir / "manifest.json", {})
    manifest["status"] = "success" if success else "failed"
    manifest["outputs"] = outputs
    manifest["reports"] = [str(report_path)]
    manifest["artifacts"] = [str(path) for path in [voiceover_wav, voiceover_txt, tts_manifest_path, tts_check_path] if path.exists()]
    manifest["failure_reason"] = failure_reason
    write_json(run_dir / "manifest.json", manifest)
    print(json.dumps({"tts_run_id": context.run_id, "run_dir": str(run_dir), "status": manifest["status"]}, ensure_ascii=False, indent=2))
    return 0 if success else 1


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    if args.command != "run":
        raise SystemExit(f"Unsupported command: {args.command}")
    return run_tts(args)


if __name__ == "__main__":
    raise SystemExit(main())
