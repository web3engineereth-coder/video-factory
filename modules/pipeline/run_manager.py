from __future__ import annotations

import argparse
import json
import sys
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path

from .path_resolver import ensure_dir, get_storage_runs_dir


@dataclass(frozen=True)
class RunContext:
    run_id: str
    project: str
    episode: str
    workflow: str
    task: str
    run_dir: Path


def build_run_id(project: str, episode: str, task: str, *, now: datetime | None = None) -> str:
    timestamp = (now or datetime.now()).strftime("%Y%m%d_%H%M%S")
    return f"{timestamp}_{project}_{episode}_{task}"


def create_run(project: str, episode: str, workflow: str, task: str) -> RunContext:
    run_id = build_run_id(project, episode, task)
    run_dir = get_storage_runs_dir() / run_id
    if run_dir.exists():
        raise FileExistsError(f"Run directory already exists: {run_dir}")

    ensure_dir(run_dir)
    ensure_dir(run_dir / "artifacts")
    ensure_dir(run_dir / "reports")
    ensure_dir(run_dir / "work")

    manifest = {
        "run_id": run_id,
        "project": project,
        "episode": episode,
        "workflow": workflow,
        "task": task,
        "status": "created",
        "created_at": datetime.now().isoformat(),
        "inputs": {},
        "outputs": {},
        "artifacts": [],
        "reports": [],
    }
    (run_dir / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (run_dir / "inputs.json").write_text("{}\n", encoding="utf-8")
    (run_dir / "outputs.json").write_text("{}\n", encoding="utf-8")
    (run_dir / "log.txt").write_text(
        f"[{datetime.now().isoformat()}] run created: {run_id}\n",
        encoding="utf-8",
    )

    return RunContext(
        run_id=run_id,
        project=project,
        episode=episode,
        workflow=workflow,
        task=task,
        run_dir=run_dir,
    )


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Manage pipeline runs.")
    subparsers = parser.add_subparsers(dest="command", required=True)

    create_parser = subparsers.add_parser("create", help="Create a new run directory.")
    create_parser.add_argument("--project", required=True)
    create_parser.add_argument("--episode", required=True)
    create_parser.add_argument("--workflow", required=True)
    create_parser.add_argument("--task", required=True)

    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    if args.command != "create":
        raise SystemExit(f"Unsupported command: {args.command}")
    context = create_run(
        project=args.project,
        episode=args.episode,
        workflow=args.workflow,
        task=args.task,
    )
    payload = asdict(context)
    payload["run_dir"] = str(context.run_dir)
    sys.stdout.write(json.dumps(payload, ensure_ascii=False, indent=2) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
