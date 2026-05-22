#!/usr/bin/env python
from __future__ import annotations

import hashlib
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
REPORT_PATH = ROOT / "cleanup_report.md"
SCAN_DIRS = ["archive", "input", "output", "source_videos", "videos"]

VIDEOS = [
    {
        "name": "Web3 = 虚拟币？",
        "folder": "videos/2026-05-18 Web3 经典错觉 01 就是虚拟币吗",
        "files": {
            "raw.mp4": "archive/episode01/source/raw01.mp4",
            "script.md": "archive/episode01/source/episode01.md",
            "subtitles.srt": "archive/episode01/masters/final01.srt",
            "cover_source.png": None,
            "cover.png": "archive/episode01/deliverables/cover01.png",
            "final.mp4": "archive/episode01/deliverables/final_publish01.mp4",
        },
        "duplicates": [
            "archive/episode01/deliverables/cover01.png == archive/episode01/publish_package/cover01.png",
            "archive/episode01/masters/final01.srt == archive/episode01/reports/final_subtitles_after_cut.srt",
            "archive/episode01/reports/final_subtitles_before_cut.srt 是剪前字幕，未采用",
        ],
        "manual": [
            "cover_source.png 没有明确 PNG 原图，已创建空文件，需要后续人工补真实截图",
            "archive/episode01/review/frames/*.jpg 是检查截图，未直接作为封面原图",
        ],
    },
    {
        "name": "ChatGPT Plus 免费了？先别激动",
        "folder": "videos/2026-05-18 ChatGPT Plus 免费了 先别激动",
        "files": {
            "raw.mp4": "input/2026-05-18 ChatGPT Plus 免费了？先别激动.mp4",
            "script.md": "content/scripts/chatgpt免费01.md",
            "subtitles.srt": "output/chatgpt免费01_剪辑字幕.srt",
            "cover_source.png": "work/chatgpt免费01/封面首帧.png",
            "cover.png": "output/chatgpt免费01_封面.png",
            "final.mp4": "output/chatgpt免费01_发布.mp4",
        },
        "duplicates": [
            "output/chatgpt免费01_发布.mp4 == output/publish_package/chatgpt免费01/chatgpt免费01_发布.mp4",
            "output/chatgpt免费01_封面.png == output/publish_package/chatgpt免费01/chatgpt免费01_封面.png",
            "output/chatgpt免费01_剪辑字幕.srt == work/chatgpt免费01/剪后字幕.srt",
        ],
        "manual": [
            "script.md 来源 content/scripts，cover_source.png 来源 work，属于补充候选来源",
        ],
    },
    {
        "name": "Web3 经典错觉 02：能登录，就算拥有？",
        "folder": "videos/2026-05-18 Web3 经典错觉 02 能登录就算拥有",
        "files": {
            "raw.mp4": "input/2026-05-18 Web3 经典错觉 02：能登录，就算拥有？.mp4",
            "script.md": "content/scripts/episode02.md",
            "subtitles.srt": "output/final02.srt",
            "cover_source.png": "work/episode02/cover_first_frame.png",
            "cover.png": "output/cover02.png",
            "final.mp4": "output/final_publish02.mp4",
        },
        "duplicates": [
            "output/final_publish02.mp4 == output/publish_package/episode02/final_publish02.mp4",
            "output/cover02.png == output/publish_package/episode02/cover02.png",
            "output/final02.srt == work/episode02/final_subtitles_after_cut.srt",
        ],
        "manual": [
            "script.md 来源 content/scripts，cover_source.png 来源 work，属于补充候选来源",
            "output/ChatGPT Image 2026年5月19日 Web3 能登录，不等于拥有.png 疑似相关图片，但未采用",
        ],
    },
]


def rel(path: Path) -> str:
    try:
        return path.relative_to(ROOT).as_posix()
    except ValueError:
        return str(path)


def file_size(path: Path) -> str:
    if not path.exists():
        return "missing"
    size = path.stat().st_size
    if size < 1024:
        return f"{size} B"
    if size < 1024 * 1024:
        return f"{size / 1024:.1f} KB"
    return f"{size / 1024 / 1024:.1f} MB"


def sha256(path: Path) -> str:
    if not path.exists() or path.is_dir():
        return ""
    digest = hashlib.sha256()
    with path.open("rb") as file:
        for chunk in iter(lambda: file.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def scanned_files() -> list[Path]:
    files: list[Path] = []
    for dirname in SCAN_DIRS:
        directory = ROOT / dirname
        if directory.exists():
            files.extend(path for path in directory.rglob("*") if path.is_file())
    return sorted(files)


def duplicate_groups(files: list[Path]) -> list[list[Path]]:
    by_hash: dict[str, list[Path]] = {}
    for path in files:
        digest = sha256(path)
        if digest:
            by_hash.setdefault(digest, []).append(path)
    return [paths for paths in by_hash.values() if len(paths) > 1]


def target_missing(folder: str) -> list[str]:
    required = [
        "meta.json",
        "raw.mp4",
        "script.md",
        "subtitles.srt",
        "cover_source.png",
        "cover.png",
        "final.mp4",
        "review.md",
    ]
    missing = []
    for name in required:
        path = ROOT / folder / name
        if not path.exists() or path.stat().st_size == 0:
            missing.append(name)
    return missing


def main() -> None:
    files = scanned_files()
    lines = [
        "# Cleanup Report",
        "",
        "本报告只记录整理结果和清理建议；没有删除、移动、改名任何旧文件。",
        "",
        "## 扫描目录",
        "",
    ]
    for dirname in SCAN_DIRS:
        status = "存在" if (ROOT / dirname).exists() else "不存在"
        lines.append(f"- `{dirname}/`：{status}")

    lines.extend(["", "## 三个视频归位结果", ""])
    for video in VIDEOS:
        folder = video["folder"]
        lines.extend([f"### {video['name']}", "", f"目标目录：`{folder}/`", ""])
        lines.extend(["| 目标文件 | 来源 | 目标状态 |", "| --- | --- | --- |"])
        for target_name, source_name in video["files"].items():
            target_path = ROOT / folder / target_name
            if source_name is None:
                source_text = "未找到明确来源"
            else:
                source_path = ROOT / source_name
                source_text = f"`{source_name}` ({file_size(source_path)})"
            lines.append(f"| `{target_name}` | {source_text} | {file_size(target_path)} |")
        for generated in ["meta.json", "review.md"]:
            target_path = ROOT / folder / generated
            lines.append(f"| `{generated}` | 新生成/标准化 | {file_size(target_path)} |")

        missing = target_missing(folder)
        lines.extend(["", "缺失文件："])
        if missing:
            lines.extend(f"- `{name}`" for name in missing)
        else:
            lines.append("- 无")

        lines.extend(["", "疑似重复："])
        lines.extend(f"- {item}" for item in video["duplicates"])

        lines.extend(["", "需要人工确认："])
        lines.extend(f"- {item}" for item in video["manual"])
        lines.append("")

    lines.extend(["## 精确重复文件", ""])
    groups = duplicate_groups(files)
    if groups:
        for paths in groups:
            lines.append("- " + "；".join(f"`{rel(path)}`" for path in paths))
    else:
        lines.append("- 未发现")

    lines.extend(
        [
            "",
            "## 后续可人工清理",
            "",
            "- `archive/` 可人工改名为 `archive_old/`",
            "- `input/` 可人工改名为 `input_old/`",
            "- `output/` 可人工改名为 `output_old/`",
            "- `source_videos/` 可人工改名为 `source_videos_old/`；当前项目根目录下未发现该目录",
            "- `scripts/` 中除 `new_video.py`、`make_cover.py`、`export.py`、`clean_report.py` 外的旧脚本仍在原地，因本次要求不删除文件，未自动清理",
            "",
        ]
    )
    REPORT_PATH.write_text("\n".join(lines), encoding="utf-8")
    print(f"created: {rel(REPORT_PATH)}")


if __name__ == "__main__":
    main()
