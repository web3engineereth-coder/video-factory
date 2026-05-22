from __future__ import annotations

from pathlib import Path
from typing import Any


def get_project_root() -> Path:
    return Path(__file__).resolve().parents[2]


def _parse_scalar(value: str) -> Any:
    stripped = value.strip()
    if stripped in {"", "null", "Null", "NULL", "~"}:
        return None
    if stripped == "true":
        return True
    if stripped == "false":
        return False
    if (stripped.startswith('"') and stripped.endswith('"')) or (stripped.startswith("'") and stripped.endswith("'")):
        return stripped[1:-1]
    return stripped


def _preprocess_yaml_lines(text: str) -> list[tuple[int, str]]:
    lines: list[tuple[int, str]] = []
    for raw_line in text.splitlines():
        line = raw_line.rstrip()
        if not line.strip():
            continue
        if line.lstrip().startswith("#"):
            continue
        indent = len(line) - len(line.lstrip(" "))
        lines.append((indent, line.strip()))
    return lines


def _parse_yaml_block(lines: list[tuple[int, str]], start: int, indent: int) -> tuple[Any, int]:
    if start >= len(lines):
        return {}, start
    _, token = lines[start]
    if token.startswith("- "):
        return _parse_yaml_list(lines, start, indent)
    return _parse_yaml_mapping(lines, start, indent)


def _parse_yaml_mapping(lines: list[tuple[int, str]], start: int, indent: int) -> tuple[dict[str, Any], int]:
    data: dict[str, Any] = {}
    index = start
    while index < len(lines):
        current_indent, token = lines[index]
        if current_indent < indent:
            break
        if current_indent > indent:
            raise ValueError(f"Invalid indentation near: {token}")
        if token.startswith("- "):
            break
        if ":" not in token:
            raise ValueError(f"Invalid mapping entry: {token}")
        key, remainder = token.split(":", 1)
        key = key.strip()
        remainder = remainder.strip()
        if remainder:
            data[key] = _parse_scalar(remainder)
            index += 1
            continue
        next_index = index + 1
        if next_index >= len(lines):
            data[key] = {}
            index = next_index
            continue
        next_indent, _ = lines[next_index]
        if next_indent <= current_indent:
            data[key] = {}
            index = next_index
            continue
        value, index = _parse_yaml_block(lines, next_index, next_indent)
        data[key] = value
    return data, index


def _parse_yaml_list(lines: list[tuple[int, str]], start: int, indent: int) -> tuple[list[Any], int]:
    items: list[Any] = []
    index = start
    while index < len(lines):
        current_indent, token = lines[index]
        if current_indent < indent:
            break
        if current_indent > indent:
            raise ValueError(f"Invalid list indentation near: {token}")
        if not token.startswith("- "):
            break
        remainder = token[2:].strip()
        if remainder:
            if ":" in remainder:
                key, rest = remainder.split(":", 1)
                mapping: dict[str, Any] = {key.strip(): _parse_scalar(rest.strip()) if rest.strip() else {}}
                index += 1
                if index < len(lines):
                    next_indent = lines[index][0]
                    if next_indent > current_indent:
                        nested, index = _parse_yaml_mapping(lines, index, next_indent)
                        mapping.update(nested)
                items.append(mapping)
                continue
            items.append(_parse_scalar(remainder))
            index += 1
            continue
        next_index = index + 1
        if next_index >= len(lines):
            items.append({})
            index = next_index
            continue
        next_indent, _ = lines[next_index]
        if next_indent <= current_indent:
            items.append({})
            index = next_index
            continue
        value, index = _parse_yaml_block(lines, next_index, next_indent)
        items.append(value)
    return items, index


def load_simple_yaml(path: Path) -> dict[str, Any]:
    lines = _preprocess_yaml_lines(path.read_text(encoding="utf-8"))
    if not lines:
        return {}
    value, index = _parse_yaml_block(lines, 0, lines[0][0])
    if index != len(lines):
        raise ValueError(f"Unexpected trailing YAML content in {path}")
    if not isinstance(value, dict):
        raise ValueError(f"Top-level YAML document must be a mapping: {path}")
    return value


_PATHS_CACHE: dict[str, Any] | None = None


def load_paths_config() -> dict[str, Any]:
    global _PATHS_CACHE
    if _PATHS_CACHE is None:
        _PATHS_CACHE = load_simple_yaml(get_project_root() / "configs" / "paths.yaml")
    return _PATHS_CACHE


def _lookup_nested(config: dict[str, Any], key: str) -> Any:
    current: Any = config
    for part in key.split("."):
        if not isinstance(current, dict) or part not in current:
            raise KeyError(f"Unknown path key: {key}")
        current = current[part]
    return current


def resolve_path(key: str) -> Path:
    config = load_paths_config()
    value = _lookup_nested(config, key)
    if not isinstance(value, str):
        raise TypeError(f"Path key does not resolve to a string: {key}")
    path = Path(value)
    return path if path.is_absolute() else get_project_root() / path


def ensure_dir(path: Path | str) -> Path:
    target = Path(path)
    target.mkdir(parents=True, exist_ok=True)
    return target


def get_storage_runs_dir() -> Path:
    return ensure_dir(resolve_path("storage.runs"))


def get_storage_work_dir() -> Path:
    return ensure_dir(resolve_path("storage.work"))


def get_storage_exports_dir() -> Path:
    return ensure_dir(resolve_path("storage.exports"))


def get_library_raw_dir() -> Path:
    return ensure_dir(resolve_path("storage.raw"))


def get_library_generated_dir() -> Path:
    return ensure_dir(resolve_path("storage.library") / "generated")
