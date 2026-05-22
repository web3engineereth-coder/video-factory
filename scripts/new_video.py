#!/usr/bin/env python
from __future__ import annotations

import argparse
import json
import re
from datetime import datetime
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
VIDEOS_DIR = ROOT / "videos"
FILES = {
    "raw": "raw.mp4",
    "script": "script.md",
    "subtitles": "subtitles.srt",
    "cover_source": "cover_source.png",
    "cover": "cover.png",
    "final": "final.mp4",
    "review": "review.md",
}


SCRIPT_TEMPLATE = """# 逐字稿

# 标题
{title}

# 封面文案

主标题：{cover_title}
副标题：{cover_subtitle}

# 标签

# 发布文案

# 置顶评论
"""


REVIEW_TEMPLATE = """# 发布时间

# 平台

# 播放

# 完播

# 点赞

# 评论

# 问题

# 下次调整
"""


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Create one simple video workspace under videos/date_slug/.")
    parser.add_argument("--date", required=True, help="Video date, for example 2026-05-18.")
    parser.add_argument("--slug", required=True, help="English slug, for example chatgpt-plus-free.")
    parser.add_argument("--column", required=True, help="Column name.")
    parser.add_argument("--title", required=True, help="Video title.")
    parser.add_argument("--cover-title", required=True, help="Large cover title.")
    parser.add_argument("--cover-subtitle", required=True, help="Small cover subtitle.")
    parser.add_argument("--status", default="draft", help="Initial status. Default: draft.")
    return parser.parse_args()


def validate_date(value: str) -> None:
    try:
        datetime.strptime(value, "%Y-%m-%d")
    except ValueError as exc:
        raise SystemExit(f"Invalid --date: {value}. Expected YYYY-MM-DD.") from exc


def validate_slug(value: str) -> None:
    if not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", value):
        raise SystemExit("Invalid --slug. Use lowercase English words, numbers, and hyphens only.")


def write_new_file(path: Path, content: str) -> bool:
    if path.exists():
        return False
    path.write_text(content, encoding="utf-8")
    return True


def main() -> None:
    args = parse_args()
    validate_date(args.date)
    validate_slug(args.slug)

    video_dir = VIDEOS_DIR / f"{args.date}_{args.slug}"
    video_dir.mkdir(parents=True, exist_ok=True)

    meta = {
        "date": args.date,
        "slug": args.slug,
        "column": args.column,
        "title": args.title,
        "cover_title": args.cover_title,
        "cover_subtitle": args.cover_subtitle,
        "status": args.status,
        "cover_frame_time": "auto",
        "green_screen_enabled": False,
        "files": FILES,
        "type": "default",
        "template": "default",
        "music": {
            "enabled": True,
            "mood": "calm_explain",
            "track_id": "",
            "path": "",
            "volume": 0.08,
        },
        "voice": {
            "enabled": True,
            "use_my_voice": True,
            "provider": "gpt_sovits",
            "output": "voice.wav",
            "volume": 1.0,
        },
        "editing": {
            "video_speed": 1.0,
            "cut_silence": False,
            "voice_speed": 1.0,
        },
    }

    created: list[Path] = []
    skipped: list[Path] = []

    meta_path = video_dir / "meta.json"
    if write_new_file(meta_path, json.dumps(meta, ensure_ascii=False, indent=2) + "\n"):
        created.append(meta_path)
    else:
        skipped.append(meta_path)

    script_path = video_dir / "script.md"
    script_content = SCRIPT_TEMPLATE.format(
        title=args.title,
        cover_title=args.cover_title,
        cover_subtitle=args.cover_subtitle,
    )
    if write_new_file(script_path, script_content):
        created.append(script_path)
    else:
        skipped.append(script_path)

    review_path = video_dir / "review.md"
    if write_new_file(review_path, REVIEW_TEMPLATE):
        created.append(review_path)
    else:
        skipped.append(review_path)

    print(f"Video folder: {video_dir.relative_to(ROOT)}")
    for path in created:
        print(f"created: {path.relative_to(ROOT)}")
    for path in skipped:
        print(f"exists:  {path.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
