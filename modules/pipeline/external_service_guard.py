from __future__ import annotations

import argparse
import json
import socket
import urllib.error
import urllib.request
from datetime import datetime
from pathlib import Path
from typing import Any

from .path_resolver import ensure_dir, get_project_root, load_simple_yaml


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Check external service health without mutating it.")
    subparsers = parser.add_subparsers(dest="command", required=True)
    check_parser = subparsers.add_parser("check", help="Check one configured external service.")
    check_parser.add_argument("--service", required=True)
    return parser.parse_args(argv)


def load_services() -> dict[str, Any]:
    return load_simple_yaml(get_project_root() / "configs" / "external_services.yaml").get("services", {})


def tcp_check(host: str, port: int, timeout: float = 3.0) -> tuple[bool, str]:
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True, "tcp reachable"
    except Exception as exc:
        return False, repr(exc)


def http_check(url: str, timeout: float = 3.0) -> tuple[bool, str]:
    request = urllib.request.Request(url, method="GET")
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return True, f"HTTP {response.status}"
    except urllib.error.HTTPError as exc:
        return True, f"HTTP {exc.code}"
    except Exception as exc:
        return False, repr(exc)


def report_dir() -> Path:
    return ensure_dir(get_project_root() / "storage" / "runs" / "service_check_latest")


def build_report(path: Path, payload: dict[str, Any]) -> None:
    lines = [
        "# Service Check Report",
        "",
        f"- service name: `{payload.get('service_name', '')}`",
        f"- api_base_url: `{payload.get('api_base_url', '')}`",
        f"- host: `{payload.get('host', '')}`",
        f"- port: `{payload.get('port', '')}`",
        f"- reachable: `{'yes' if payload.get('reachable') else 'no'}`",
        f"- check_time: `{payload.get('check_time', '')}`",
        f"- failure_reason: {payload.get('failure_reason', '') or '(none)' }",
        f"- suggested_next_action: {payload.get('suggested_next_action', '')}",
    ]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def check_service(service_key: str, *, emit: bool = True) -> tuple[dict[str, Any], int]:
    services = load_services()
    if service_key not in services:
        raise SystemExit(f"Unknown service: {service_key}")
    service = services[service_key]
    health = service.get("health_check", {}) if isinstance(service, dict) else {}
    host = str(health.get("host", "127.0.0.1"))
    port = int(health.get("port", 0))
    api_base_url = str(service.get("api_base_url", ""))
    endpoint = str(service.get("tts_endpoint", "")).strip()

    reachable, note = tcp_check(host, port)
    http_reachable = None
    http_note = ""
    if reachable and endpoint:
        http_reachable, http_note = http_check(api_base_url.rstrip("/") + endpoint)

    payload = {
        "service_key": service_key,
        "service_name": str(service.get("name", service_key)),
        "api_base_url": api_base_url,
        "host": host,
        "port": port,
        "reachable": bool(reachable and (http_reachable is not False)),
        "check_time": datetime.now().isoformat(),
        "failure_reason": "" if reachable and (http_reachable is not False) else (http_note or note),
        "suggested_next_action": (
            "Start the external GPT-SoVITS API service on 127.0.0.1:9880, then rerun the guard."
            if not (reachable and (http_reachable is not False))
            else "Service is available. Downstream workflows may proceed."
        ),
        "tcp_check": note,
        "http_check": http_note,
    }
    out_dir = report_dir()
    (out_dir / "service_check.json").write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    build_report(out_dir / "service_check_report.md", payload)
    if emit:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    return payload, 0 if payload["reachable"] else 1


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    if args.command != "check":
        raise SystemExit(f"Unsupported command: {args.command}")
    _, code = check_service(args.service, emit=True)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
