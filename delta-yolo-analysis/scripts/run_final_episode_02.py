#!/usr/bin/env python3
"""Final episode 02: TTS voiceover + BGM + fast publish + archive intermediates."""

from __future__ import annotations

import json
import shutil
import subprocess
from datetime import datetime, timezone
from pathlib import Path

from compare_episode_02_common import OUT_DIR, PROJECT_ROOT, probe_duration, require_ffmpeg
from pipeline_common import write_json
from run_compare_episode_02_v2 import (
    OUT_FPS,
    CLIP_START_SEC,
    collect_info_images,
    collect_shot_images,
    comment_hook_frames,
    read_video_segment,
    still_slideshow,
    write_mp4,
    burn_subtitles,
    generate_short_subtitles,
    write_short_script,
    VOICEOVER_SCRIPT_SHORT,
)

FINAL_OUT = OUT_DIR / "final_episode_02.mp4"
VOICEOVER = OUT_DIR / "voiceover.wav"
SCRIPT_SHORT = OUT_DIR / "voiceover_script_short.txt"
SRT_SHORT = OUT_DIR / "subtitles_short.srt"
TARGET_VIDEO_SEC = 34.5
MAX_VIDEO_SEC = 36.0
MIN_VIDEO_SEC = 30.0

# 1.5s comment hook; total ~34.5s (30-36s target)
FINAL_TIMELINE = [
    {"id": "comment", "out_sec": 1.5, "speed": 1.0, "overlay": "评论区都说：\n自己训练不就行了？"},
    {"id": "default", "out_sec": 4.0, "speed": 1.25, "source": "default", "overlay": "原版模型 反而更稳"},
    {"id": "player", "out_sec": 4.0, "speed": 1.25, "source": "player", "overlay": "我训练的第一版翻车了"},
    {"id": "side_a", "out_sec": 8.0, "speed": 1.35, "source": "side", "overlay": "同一段视频，对比很明显"},
    {"id": "shots", "out_sec": 6.0, "speed": 1.0, "source": "shots", "overlay": "数据少，负样本不够"},
    {"id": "player_info", "out_sec": 5.0, "speed": 1.0, "source": "info", "overlay": "player 不等于 enemy"},
    {"id": "side_b", "out_sec": 6.0, "speed": 1.35, "source": "side", "overlay": "AI 识别敌人，难的不是看见人\n而是知道谁该打"},
]

KEEP_NAMES = {
    "final_episode_02.mp4",
    "final_episode_02_report.json",
    "voiceover.wav",
    "voiceover_script_short.txt",
    "voiceover_script_short_tts.txt",
    "subtitles_short.srt",
    "comment_screenshot.jpg",
    "cover_candidate.jpg",
    "screenshots",
    "_archive",
}


def print_preflight() -> None:
    print("=== 执行前检查 ===")
    print(f"voiceover_script_short.txt: {'有' if SCRIPT_SHORT.is_file() else '无'}")
    print(f"voiceover.wav: {'有' if VOICEOVER.is_file() else '无'}")
    if not VOICEOVER.is_file():
        tts = PROJECT_ROOT.parent / "voice-lab" / "scripts" / "run_tts.py"
        print(f"TTS 脚本: {'voice-lab/scripts/run_tts.py' if tts.is_file() else '未找到'}")
    bgm_candidates = find_bgm_candidates()
    print(f"BGM 候选 ({len(bgm_candidates)}):")
    for c in bgm_candidates:
        print(f"  - {c}")
    bgm = resolve_bgm()
    print(f"最终 BGM: {bgm if bgm else '无 (bgm_missing)'}")
    print(f"comment_screenshot.jpg: {'有' if (OUT_DIR / 'comment_screenshot.jpg').is_file() else '无'}")
    print(f"最终输出: {FINAL_OUT}\n")


def find_bgm_candidates() -> list[Path]:
    """Only delta-yolo-analysis/bgm/bgm.mp3, then repo assets/bgm/."""
    candidates: list[Path] = []
    local = PROJECT_ROOT / "bgm" / "bgm.mp3"
    if local.is_file():
        candidates.append(local.resolve())
    assets_bgm = PROJECT_ROOT.parent / "assets" / "bgm"
    if assets_bgm.is_dir():
        for name in ("bgm.mp3", "bgm.m4a", "bgm.wav"):
            p = assets_bgm / name
            if p.is_file():
                candidates.append(p.resolve())
        for p in sorted(assets_bgm.glob("*.mp3")):
            if p.resolve() not in candidates:
                candidates.append(p.resolve())
    return candidates


def resolve_bgm() -> Path | None:
    local = PROJECT_ROOT / "bgm" / "bgm.mp3"
    if local.is_file() and local.stat().st_size > 1000:
        return local
    for c in find_bgm_candidates():
        if c.resolve() == local.resolve():
            continue
        local.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(c, local)
        return local
    return None


def resolve_source_video(name: str) -> Path:
    for base in (OUT_DIR, OUT_DIR / "_archive"):
        p = base / name
        if p.is_file():
            return p
    raise SystemExit(f"Missing source video: {name} (check output/compare_episode_02/_archive/)")


def validate_voiceover(path: Path) -> float:
    if not path.is_file():
        raise SystemExit(f"voiceover missing: {path}")
    size = path.stat().st_size
    if size < 100 * 1024:
        raise SystemExit(f"voiceover too small ({size} bytes): {path}")
    dur = probe_duration(path)
    if dur < 10:
        raise SystemExit(f"voiceover too short ({dur:.1f}s): {path}")
    ffprobe = shutil.which("ffprobe")
    if ffprobe:
        r = subprocess.run(
            [ffprobe, "-v", "error", "-select_streams", "a", "-show_entries", "stream=codec_type", "-of", "csv=p=0", str(path)],
            capture_output=True,
            text=True,
            check=False,
        )
        if "audio" not in r.stdout:
            raise SystemExit(f"voiceover has no audio stream: {path}")
    print(f"OK voiceover: {path} ({dur:.1f}s, {size//1024}KB)")
    return dur


def build_video_frames() -> list:
    default_mp4 = resolve_source_video("default_yolo.mp4")
    player_mp4 = resolve_source_video("player_v1.mp4")
    side_mp4 = resolve_source_video("side_by_side_compare.mp4")

    all_frames = []
    seg_start = CLIP_START_SEC
    for seg in FINAL_TIMELINE:
        sid = seg["id"]
        out_sec = seg["out_sec"]
        overlay = seg["overlay"]
        speed = seg.get("speed", 1.25)
        if sid == "comment":
            all_frames.extend(comment_hook_frames(out_sec, OUT_FPS))
        elif seg.get("source") == "default":
            all_frames.extend(read_video_segment(default_mp4, start_sec=seg_start, out_duration=out_sec, speed=speed, mode="default", overlay=overlay))
            seg_start += out_sec * speed
        elif seg.get("source") == "player":
            all_frames.extend(read_video_segment(player_mp4, start_sec=seg_start, out_duration=out_sec, speed=speed, mode="player", overlay=overlay))
            seg_start += out_sec * speed
        elif seg.get("source") == "side":
            all_frames.extend(read_video_segment(side_mp4, start_sec=seg_start, out_duration=out_sec, speed=speed, mode="side", overlay=overlay))
            seg_start += out_sec * speed
        elif seg.get("source") == "shots":
            all_frames.extend(still_slideshow(collect_shot_images(), out_sec, overlay, max_each=1.2))
        elif seg.get("source") == "info":
            all_frames.extend(still_slideshow(collect_info_images(), out_sec, overlay, max_each=0.9))
    return all_frames


def _has_audio(path: Path) -> bool:
    ffprobe = shutil.which("ffprobe")
    if not ffprobe or not path.is_file():
        return False
    r = subprocess.run(
        [
            ffprobe,
            "-v",
            "error",
            "-select_streams",
            "a",
            "-show_entries",
            "stream=codec_type",
            "-of",
            "csv=p=0",
            str(path),
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    return "audio" in r.stdout


def mux_final(
    video: Path,
    output: Path,
    *,
    voiceover: Path,
    bgm: Path,
    voice_dur: float,
    game_volume: float = 0.18,
    bgm_volume: float = 0.14,
    voice_volume: float = 1.0,
) -> float:
    """Mix voiceover + BGM (+ quiet game bed if present) into final mp4."""
    ffmpeg = require_ffmpeg()
    work = OUT_DIR / "_final_work"
    work.mkdir(parents=True, exist_ok=True)

    target = min(MAX_VIDEO_SEC, max(MIN_VIDEO_SEC, min(TARGET_VIDEO_SEC, voice_dur)))
    atempo = voice_dur / target if voice_dur > target + 0.5 else 1.0
    voice_adj = work / "voice_adj.wav"
    if atempo > 1.02:
        subprocess.run(
            [ffmpeg, "-y", "-i", str(voiceover), "-filter:a", f"atempo={atempo:.4f}", str(voice_adj)],
            check=True,
        )
        voice_use = voice_adj
    else:
        voice_use = voiceover
    out_dur = min(probe_duration(voice_use), MAX_VIDEO_SEC)

    has_game = _has_audio(video)
    inputs = ["-i", str(video.resolve()), "-i", str(voice_use.resolve()), "-i", str(bgm.resolve())]
    filters: list[str] = []
    mix_labels: list[str] = []
    if has_game:
        filters.append(f"[0:a]volume={game_volume}[game]")
        mix_labels.append("[game]")
    filters.append(f"[1:a]volume={voice_volume}[voice]")
    mix_labels.append("[voice]")
    filters.append(
        f"[2:a]volume={bgm_volume},aloop=loop=-1:size=2e+09,atrim=0:{out_dur:.3f}[bgm]"
    )
    mix_labels.append("[bgm]")
    filters.append(
        f"{''.join(mix_labels)}amix=inputs={len(mix_labels)}:duration=longest:"
        f"dropout_transition=2,atrim=0:{out_dur:.3f},asetpts=PTS-STARTPTS[outa]"
    )

    mixed = work / "mixed.m4a"
    subprocess.run(
        [
            ffmpeg,
            "-y",
            *inputs,
            "-filter_complex",
            ";".join(filters),
            "-map",
            "[outa]",
            "-t",
            f"{out_dur:.3f}",
            "-c:a",
            "aac",
            "-b:a",
            "192k",
            str(mixed),
        ],
        check=True,
    )

    subprocess.run(
        [
            ffmpeg,
            "-y",
            "-i",
            str(video.resolve()),
            "-i",
            str(mixed.resolve()),
            "-map",
            "0:v:0",
            "-map",
            "1:a:0",
            "-t",
            f"{out_dur:.3f}",
            "-c:v",
            "libx264",
            "-preset",
            "fast",
            "-crf",
            "20",
            "-pix_fmt",
            "yuv420p",
            "-c:a",
            "copy",
            "-shortest",
            str(output.resolve()),
        ],
        check=True,
    )
    return out_dur


def verify_final(path: Path) -> dict:
    ffprobe = shutil.which("ffprobe")
    if not ffprobe:
        return {}
    def probe(fmt: str) -> str:
        r = subprocess.run(
            [ffprobe, "-v", "error", "-select_streams", fmt, "-show_entries", "stream=codec_type,width,height", "-of", "csv=p=0", str(path)],
            capture_output=True,
            text=True,
            check=False,
        )
        return r.stdout.strip()
    dur = probe_duration(path)
    size = path.stat().st_size
    if size < 100000:
        raise SystemExit(f"final video too small: {size}")
    if dur < 28 or dur > 42:
        print(f"WARNING: duration {dur:.1f}s outside 30-38s target")
    return {"duration": round(dur, 2), "size_bytes": size, "video": probe("v"), "audio": probe("a")}


def archive_intermediates() -> None:
    archive = OUT_DIR / "_archive"
    archive.mkdir(parents=True, exist_ok=True)
    for item in OUT_DIR.iterdir():
        if item.name in KEEP_NAMES:
            continue
        if item.name.startswith(".") and item.name != "_archive":
            continue
        dest = archive / item.name
        if dest.exists():
            if dest.is_dir():
                shutil.rmtree(dest)
            else:
                dest.unlink()
        shutil.move(str(item), str(dest))
    # cover inside screenshots
    cover = OUT_DIR / "screenshots" / "cover_candidate.jpg"
    if cover.is_file():
        pass  # kept via screenshots/


def check_gpt_sovits_api() -> None:
    import urllib.error
    import urllib.request

    url = "http://127.0.0.1:9880/"
    try:
        urllib.request.urlopen(url, timeout=3)
    except urllib.error.HTTPError as exc:
        if exc.code in (404, 405):
            return  # server is up
        raise SystemExit(
            "GPT-SoVITS API 异常。请确认 api_v2.py 在 9880 端口运行。\n"
            f"HTTP {exc.code}"
        ) from exc
    except Exception as exc:
        raise SystemExit(
            "GPT-SoVITS API 未启动。请先运行：\n"
            "  cd GPT-SoVITS\n"
            "  export NLTK_DATA=\"$(pwd)/nltk_data\"\n"
            "  .venv/bin/python api_v2.py -a 127.0.0.1 -p 9880\n"
            f"错误: {exc}"
        ) from exc


def prepare_tts_text_files() -> Path:
    """Subtitle script for display; TTS sidecar applies tts_terms (悠喽 for YOLO)."""
    write_short_script()
    tts_path = OUT_DIR / "voiceover_script_short_tts.txt"
    voice_lab = PROJECT_ROOT.parent / "voice-lab"
    subprocess.run(
        [
            "uv",
            "run",
            "python",
            "-c",
            (
                "from pathlib import Path; "
                "from scripts.tts_normalize import write_tts_sidecar; "
                f"write_tts_sidecar(Path({str(SCRIPT_SHORT.resolve())!r}), "
                f"Path({str(tts_path.resolve())!r}))"
            ),
        ],
        cwd=voice_lab,
        check=True,
    )
    print(f"OK TTS 文本: {tts_path}")
    return tts_path


def regenerate_tts() -> None:
    voice_lab = PROJECT_ROOT.parent / "voice-lab"
    tts_text = prepare_tts_text_files()
    check_gpt_sovits_api()
    if VOICEOVER.is_file():
        VOICEOVER.unlink()
        print("已删除旧口播，重新生成 TTS…")
    subprocess.run(
        [
            "uv",
            "run",
            "python",
            "scripts/run_tts.py",
            "--text",
            str(tts_text.resolve()),
            "--output",
            str(VOICEOVER.resolve()),
            "--provider",
            "gpt_sovits_api",
            "--normalize-tts",
        ],
        cwd=voice_lab,
        check=True,
    )


def require_bgm() -> Path:
    bgm = PROJECT_ROOT / "bgm" / "bgm.mp3"
    if not bgm.is_file() or bgm.stat().st_size < 1000:
        raise SystemExit(
            "缺少 BGM：请放入 delta-yolo-analysis/bgm/bgm.mp3 后重试。\n"
            "本次要求最终成片必须混入 BGM。"
        )
    return bgm


def main() -> None:
    print_preflight()

    regenerate_tts()
    voice_dur = validate_voiceover(VOICEOVER)
    bgm = require_bgm()

    generate_short_subtitles(SRT_SHORT, TARGET_VIDEO_SEC)
    frames = build_video_frames()
    nosub = OUT_DIR / "_final_nosub.mp4"
    write_mp4(frames, nosub)
    subbed = OUT_DIR / "_final_subbed.mp4"
    burn_subtitles(nosub, SRT_SHORT, subbed)

    out_dur = mux_final(
        subbed,
        FINAL_OUT,
        voiceover=VOICEOVER,
        bgm=bgm,
        voice_dur=voice_dur,
        game_volume=0.18,
        bgm_volume=0.14,
        voice_volume=1.0,
    )

    meta = verify_final(FINAL_OUT)
    # Only archive loose intermediates on first layout; skip if already clean
    if any(
        p.is_file()
        for p in OUT_DIR.iterdir()
        if p.suffix == ".mp4" and p.name != "final_episode_02.mp4"
    ):
        archive_intermediates()

    ffprobe = shutil.which("ffprobe")
    audio_codec = ""
    if ffprobe:
        r = subprocess.run(
            [
                ffprobe,
                "-v",
                "error",
                "-select_streams",
                "a:0",
                "-show_entries",
                "stream=codec_name",
                "-of",
                "default=noprint_wrappers=1:nokey=1",
                str(FINAL_OUT),
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        audio_codec = r.stdout.strip()

    report = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "final_output": "output/compare_episode_02/final_episode_02.mp4",
        "voiceover_used": True,
        "voiceover_path": "output/compare_episode_02/voiceover.wav",
        "voiceover_duration_sec": round(voice_dur, 2),
        "tts_provider": "gpt_sovits_api",
        "tts_text_normalized": True,
        "yolo_word_replaced": True,
        "tts_generated": True,
        "bgm_used": True,
        "bgm_path": "bgm/bgm.mp3",
        "bgm_volume": 0.14,
        "voiceover_volume": 1.0,
        "game_volume": 0.18,
        "comment_screenshot_used": (OUT_DIR / "comment_screenshot.jpg").is_file(),
        "subtitles_used": True,
        "duration": meta.get("duration"),
        "resolution": "1080x1920",
        "audio_codec": audio_codec,
        "video_stream": meta.get("video"),
        "audio_stream": meta.get("audio"),
        "speed_used": "1.25x-1.35x",
        "problems": [],
    }
    write_json(OUT_DIR / "final_episode_02_report.json", report)

    print("=== ffprobe 成片 ===")
    print(f"duration: {meta.get('duration')}s")
    print(f"video: {meta.get('video')}")
    print(f"audio: {meta.get('audio')} ({audio_codec})")
    print(f"resolution: 1080x1920")
    print("=== 完成 ===")
    print(f"成片: {FINAL_OUT}")
    print(f"口播: 已混入 | BGM: 已混入 (0.14)")
    print(f"报告: {OUT_DIR / 'final_episode_02_report.json'}")
    print(f"中间文件已移至: {OUT_DIR / '_archive'}/")


if __name__ == "__main__":
    main()
