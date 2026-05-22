#!/usr/bin/env python
from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
from datetime import datetime
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
INBOX_DIR = ROOT / "inbox"
VIDEOS_DIR = ROOT / "videos"
PROCESSED_PATH = INBOX_DIR / "processed.json"
VIDEO_EXTS = {".mp4", ".mov"}
FILES = {
    "raw": "raw.mp4",
    "script": "script.md",
    "subtitles": "subtitles.srt",
    "cover_source": "cover_source.png",
    "cover": "cover.png",
    "final": "final.mp4",
    "review": "review.md",
}
ASSET_DIRS = [
    ROOT / "assets" / "video" / "talking_head",
    ROOT / "assets" / "video" / "screen_record",
    ROOT / "assets" / "video" / "game_delta",
    ROOT / "assets" / "video" / "broll",
    ROOT / "assets" / "video" / "raw_uploads",
    ROOT / "assets" / "voice" / "source_videos",
    ROOT / "assets" / "voice" / "raw_audio",
    ROOT / "assets" / "voice" / "clean_samples",
    ROOT / "assets" / "voice" / "generated",
    ROOT / "assets" / "music" / "licensed",
    ROOT / "assets" / "music" / "platform_free",
    ROOT / "assets" / "music" / "ai_generated",
    ROOT / "assets" / "music" / "game_energy",
    ROOT / "assets" / "music" / "tech_dark",
    ROOT / "assets" / "music" / "calm_explain",
    ROOT / "assets" / "templates",
]

SCRIPT_TEMPLATE = """# 逐字稿

# 标题

# 封面文案

主标题：
副标题：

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

TOKEN_MAP = [
    ("chatgpt", "chatgpt"),
    ("gpt", "gpt"),
    ("claude", "claude"),
    ("gemini", "gemini"),
    ("openai", "openai"),
    ("plus", "plus"),
    ("web3", "web3"),
    ("ai", "ai"),
    ("免费", "free"),
    ("虚拟币", "crypto"),
    ("经典错觉", "misunderstanding"),
    ("能登录", "login"),
    ("登录", "login"),
    ("拥有", "own"),
    ("钱包", "wallet"),
    ("合约", "contract"),
    ("链", "chain"),
    ("电脑", "computer"),
    ("技巧", "tips"),
    ("风险", "risk"),
]


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Process new videos from inbox/ into videos/date_slug/.")
    parser.add_argument("--force", action="store_true", help="Reprocess inbox files, filling only missing or empty outputs.")
    return parser.parse_args()


def load_processed() -> dict:
    if not PROCESSED_PATH.exists():
        return {"processed": []}
    try:
        data = json.loads(PROCESSED_PATH.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return {"processed": []}
    if not isinstance(data.get("processed"), list):
        return {"processed": []}
    return data


def save_processed(data: dict) -> None:
    PROCESSED_PATH.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def processed_entry(data: dict, source_name: str) -> dict | None:
    for item in data.get("processed", []):
        if item.get("source") == source_name:
            return item
    return None


def parse_date_and_title(path: Path) -> tuple[str, str]:
    stem = path.stem.strip()
    match = re.search(r"(20\d{2}-\d{2}-\d{2})", stem)
    if match:
        date = match.group(1)
        title = (stem[: match.start()] + stem[match.end() :]).strip(" -_")
    else:
        date = datetime.now().strftime("%Y-%m-%d")
        title = stem
    title = re.sub(r"[_-]+", " ", title)
    title = re.sub(r"\s+", " ", title).strip()
    return date, title or "untitled"


def slugify(title: str) -> str:
    lower = title.lower()
    tokens: list[str] = []
    for source, target in TOKEN_MAP:
        if source == "gpt" and "chatgpt" in lower:
            continue
        if source.lower() in lower:
            tokens.append(target)
    for token in re.findall(r"[a-z0-9]+", lower):
        if token not in tokens:
            tokens.append(token)
    deduped: list[str] = []
    for token in tokens:
        if token and token not in deduped:
            deduped.append(token)
    return "-".join(deduped[:5]) or "video"


def unique_video_dir(date: str, slug: str) -> Path:
    base = VIDEOS_DIR / f"{date}_{slug}"
    if not base.exists():
        return base
    for index in range(2, 100):
        candidate = VIDEOS_DIR / f"{date}_{slug}-{index}"
        if not candidate.exists():
            return candidate
    raise SystemExit(f"Could not create a unique folder for {date}_{slug}")


def column_for(title: str) -> str:
    if re.search(r"ChatGPT|AI|GPT|Claude|Gemini", title, flags=re.IGNORECASE):
        return "AI 工具"
    if re.search(r"Web3|钱包|虚拟币|链|合约", title, flags=re.IGNORECASE):
        return "Web3 入门"
    return "电脑技巧"


def section_text(markdown: str, heading: str) -> str:
    pattern = re.compile(rf"^#\s*{re.escape(heading)}\s*$", re.MULTILINE)
    match = pattern.search(markdown)
    if not match:
        return ""
    start = match.end()
    next_heading = re.search(r"^#\s+", markdown[start:], re.MULTILINE)
    end = start + next_heading.start() if next_heading else len(markdown)
    return markdown[start:end].strip()


def cover_from_script(script_path: Path) -> tuple[str | None, str | None]:
    if not script_path.exists():
        return None, None
    markdown = script_path.read_text(encoding="utf-8")
    section = section_text(markdown, "封面文案")
    if not section:
        return None, None
    main = None
    sub = None
    plain_lines = []
    for raw_line in section.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        if line.startswith("主标题："):
            main = line.split("：", 1)[1].strip() or None
        elif line.startswith("副标题："):
            sub = line.split("：", 1)[1].strip() or None
        else:
            plain_lines.append(line)
    if main is None and plain_lines:
        main = plain_lines[0]
    if sub is None and len(plain_lines) > 1:
        sub = plain_lines[1]
    return main, sub


def infer_cover(title: str) -> tuple[str, str]:
    if "ChatGPT" in title and "Plus" in title:
        return "Plus 免费？", "先看条件"
    if "能登录" in title:
        return "能登录，就算拥有？", "先看条件"
    if "虚拟币" in title:
        return "Web3 = 虚拟币？", "先看规则"
    parts = re.split(r"[？?！!，,：:]", title, maxsplit=1)
    return (parts[0].strip() or title, parts[1].strip() if len(parts) > 1 else "")


def safe_copy(source: Path, target: Path) -> bool:
    if target.exists() and target.stat().st_size > 0:
        return False
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(source, target)
    return True


def safe_write(path: Path, content: str) -> bool:
    if path.exists() and path.stat().st_size > 0:
        return False
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    return True


def run_script(
    script_name: str,
    video_dir: Path,
    extra_args: list[str] | None = None,
    *,
    allow_failure: bool = False,
) -> None:
    cmd = [sys.executable, str(ROOT / "scripts" / script_name), str(video_dir)]
    if extra_args:
        cmd.extend(extra_args)
    result = subprocess.run(cmd, cwd=ROOT, text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=False)
    if result.stdout.strip():
        print(result.stdout.strip())
    if result.returncode != 0:
        if allow_failure:
            message = result.stderr.strip() or result.stdout.strip() or f"{script_name} failed"
            print(f"warning: {message}")
            return
        raise SystemExit(result.stderr.strip() or result.stdout.strip() or f"{script_name} failed")


def ensure_asset_dirs() -> None:
    for path in ASSET_DIRS:
        path.mkdir(parents=True, exist_ok=True)


def create_or_update_meta(video_dir: Path, date: str, slug: str, title: str, script_path: Path) -> None:
    cover_title, cover_subtitle = cover_from_script(script_path)
    if not cover_title:
        cover_title, cover_subtitle = infer_cover(title)
    meta_path = video_dir / "meta.json"
    existing = {}
    if meta_path.exists():
        try:
            existing = json.loads(meta_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            existing = {}
    meta = {
        **existing,
        "date": date,
        "slug": slug,
        "column": column_for(title),
        "title": title,
        "cover_title": existing.get("cover_title") or cover_title,
        "cover_subtitle": existing.get("cover_subtitle") or (cover_subtitle or ""),
        "status": existing.get("status", "draft"),
        "cover_frame_time": existing.get("cover_frame_time", "auto"),
        "green_screen_enabled": existing.get("green_screen_enabled", False),
        "files": existing.get("files", FILES),
        "type": existing.get("type", "default"),
        "template": existing.get("template", "default"),
        "music": {
            "enabled": True,
            "mood": "calm_explain",
            "track_id": "",
            "path": "",
            "volume": 0.08,
            **existing.get("music", {}),
        },
        "voice": {
            "enabled": True,
            "use_my_voice": True,
            "provider": "gpt_sovits",
            "output": "voice.wav",
            "volume": 1.0,
            **existing.get("voice", {}),
        },
        "editing": {
            "video_speed": 1.0,
            "cut_silence": False,
            "voice_speed": 1.0,
            **existing.get("editing", {}),
        },
    }
    meta_path.write_text(json.dumps(meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def target_for(source: Path, processed: dict, force: bool) -> tuple[Path, str, str, str]:
    entry = processed_entry(processed, source.name)
    date, title = parse_date_and_title(source)
    slug = slugify(title)
    if force and entry and entry.get("target"):
        folder = ROOT / str(entry["target"])
        return folder, date, slug, title
    folder = unique_video_dir(date, slug)
    actual_slug = folder.name.split("_", 1)[1] if "_" in folder.name else slug
    return folder, date, actual_slug, title


def process_video(source: Path, processed: dict, force: bool) -> Path | None:
    entry = processed_entry(processed, source.name)
    if entry and not force:
        print(f"skip processed: {source.name}")
        return None

    video_dir, date, slug, title = target_for(source, processed, force)
    video_dir.mkdir(parents=True, exist_ok=True)

    safe_copy(source, video_dir / "raw.mp4")
    inbox_script = source.with_suffix(".md")
    if inbox_script.exists():
        safe_copy(inbox_script, video_dir / "script.md")
    else:
        safe_write(video_dir / "script.md", SCRIPT_TEMPLATE)

    create_or_update_meta(video_dir, date, slug, title, video_dir / "script.md")
    run_script("select_template.py", video_dir)
    run_script("select_music.py", video_dir)

    if not (video_dir / "cover_source.png").exists() or (video_dir / "cover_source.png").stat().st_size == 0:
        run_script("make_cover_source.py", video_dir)
    if not (video_dir / "cover.png").exists() or (video_dir / "cover.png").stat().st_size == 0:
        run_script("make_cover.py", video_dir)
    voice_ref = ROOT / "assets" / "voice" / "my_ref.wav"
    meta = json.loads((video_dir / "meta.json").read_text(encoding="utf-8"))
    voice_enabled = bool(meta.get("voice", {}).get("enabled", True))
    if voice_enabled and voice_ref.exists():
        voice_output = video_dir / str(meta.get("voice", {}).get("output", "voice.wav"))
        if not voice_output.exists() or voice_output.stat().st_size == 0:
            run_script("make_voice.py", video_dir, allow_failure=True)
    if not (video_dir / "subtitles.srt").exists() or (video_dir / "subtitles.srt").stat().st_size == 0:
        run_script("make_subtitles.py", video_dir)
    if not (video_dir / "final.mp4").exists() or (video_dir / "final.mp4").stat().st_size == 0:
        run_script("export.py", video_dir)
    safe_write(video_dir / "review.md", REVIEW_TEMPLATE)

    target = video_dir.relative_to(ROOT).as_posix()
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    if entry:
        entry["target"] = target
        entry["processed_at"] = now
    else:
        processed.setdefault("processed", []).append({"source": source.name, "target": target, "processed_at": now})

    print("")
    print(f"done: {target}")
    print(f"cover: {target}/cover.png")
    print(f"video: {target}/final.mp4")
    print(f"subtitles: {target}/subtitles.srt")
    return video_dir


def main() -> None:
    args = parse_args()
    INBOX_DIR.mkdir(parents=True, exist_ok=True)
    VIDEOS_DIR.mkdir(parents=True, exist_ok=True)
    ensure_asset_dirs()
    processed = load_processed()
    sources = sorted(path for path in INBOX_DIR.iterdir() if path.is_file() and path.suffix.lower() in VIDEO_EXTS)
    if not sources:
        print("No new videos found in inbox/.")
        save_processed(processed)
        return
    for source in sources:
        process_video(source, processed, args.force)
        save_processed(processed)


if __name__ == "__main__":
    main()
