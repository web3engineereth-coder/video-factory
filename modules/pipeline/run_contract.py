from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4


@dataclass(frozen=True)
class RunContract:
    run_id: str
    pipeline_name: str
    run_dir: Path
    manifest_path: Path
    log_path: Path


def utc_timestamp() -> str:
    return datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")


def new_run_id() -> str:
    return uuid4().hex[:8]


def create_run_dir(base_runs_dir: Path | str, pipeline_name: str, *, run_id: str | None = None) -> RunContract:
    base_path = Path(base_runs_dir)
    run_token = run_id or new_run_id()
    run_dir = base_path / pipeline_name / f"{utc_timestamp()}_{run_token}"
    run_dir.mkdir(parents=True, exist_ok=False)
    manifest_path = run_dir / "manifest.json"
    log_path = run_dir / "log.txt"
    return RunContract(
        run_id=run_token,
        pipeline_name=pipeline_name,
        run_dir=run_dir,
        manifest_path=manifest_path,
        log_path=log_path,
    )


def write_manifest(contract: RunContract, payload: dict) -> Path:
    data = {
        "run_id": contract.run_id,
        "pipeline_name": contract.pipeline_name,
        "run_dir": str(contract.run_dir),
        "created_at": datetime.now(timezone.utc).isoformat(),
        **payload,
    }
    contract.manifest_path.write_text(
        json.dumps(data, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    return contract.manifest_path


def init_log(contract: RunContract, header: str | None = None) -> Path:
    lines = [f"[{datetime.now(timezone.utc).isoformat()}] run created: {contract.run_id}"]
    if header:
        lines.append(header)
    contract.log_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return contract.log_path


def append_log(contract: RunContract, message: str) -> None:
    timestamp = datetime.now(timezone.utc).isoformat()
    with contract.log_path.open("a", encoding="utf-8") as handle:
        handle.write(f"[{timestamp}] {message}\n")
