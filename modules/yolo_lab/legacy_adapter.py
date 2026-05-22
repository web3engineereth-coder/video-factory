from __future__ import annotations

import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

from modules.pipeline.path_resolver import ensure_dir, get_project_root


@dataclass(frozen=True)
class LegacyRunResult:
    command: list[str]
    returncode: int
    stdout: str
    stderr: str
    legacy_output_path: str
    legacy_report_path: str
    legacy_frames_dir: str


def _delta_root() -> Path:
    return get_project_root() / "delta-yolo-analysis"


def legacy_python() -> Path:
    candidate = _delta_root() / ".venv" / "bin" / "python"
    if candidate.is_file():
        return candidate
    return Path(sys.executable)


def append_log(log_path: Path, message: str) -> None:
    with log_path.open("a", encoding="utf-8") as handle:
        handle.write(message.rstrip() + "\n")


def run_legacy_analyze_video(
    *,
    input_video: Path,
    model: Path,
    output_video: Path,
    report_path: Path,
    frames_dir: Path,
    conf: float,
    device: str,
    sample_rate: int,
    log_path: Path,
) -> LegacyRunResult:
    ensure_dir(output_video.parent)
    ensure_dir(report_path.parent)
    ensure_dir(frames_dir)

    cmd = [
        str(legacy_python()),
        str(_delta_root() / "scripts" / "analyze_video.py"),
        "--input",
        str(input_video),
        "--model",
        str(model),
        "--conf",
        str(conf),
        "--sample-rate",
        str(sample_rate),
        "--output",
        str(output_video),
        "--report",
        str(report_path),
        "--frames-dir",
        str(frames_dir),
        "--device",
        device,
    ]
    append_log(log_path, f"legacy command: {' '.join(cmd)}")
    result = subprocess.run(
        cmd,
        cwd=_delta_root(),
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        check=False,
    )
    if result.stdout.strip():
        append_log(log_path, f"legacy stdout:\n{result.stdout.rstrip()}")
    if result.stderr.strip():
        append_log(log_path, f"legacy stderr:\n{result.stderr.rstrip()}")
    append_log(log_path, f"legacy return code: {result.returncode}")
    return LegacyRunResult(
        command=cmd,
        returncode=result.returncode,
        stdout=result.stdout,
        stderr=result.stderr,
        legacy_output_path=str(output_video),
        legacy_report_path=str(report_path),
        legacy_frames_dir=str(frames_dir),
    )


def copy_file_if_exists(source: Path, target: Path) -> bool:
    if not source.is_file():
        return False
    ensure_dir(target.parent)
    shutil.copy2(source, target)
    return True


def copy_tree_if_exists(source: Path, target: Path) -> bool:
    if not source.is_dir():
        return False
    if target.exists():
        shutil.rmtree(target)
    shutil.copytree(source, target)
    return True
