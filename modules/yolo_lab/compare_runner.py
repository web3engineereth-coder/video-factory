from __future__ import annotations

import argparse
import json
import subprocess
from dataclasses import asdict
from pathlib import Path

from modules.pipeline.path_resolver import ensure_dir, get_project_root, load_simple_yaml
from modules.pipeline.run_manager import create_run

from .compare_metrics import summarize_metrics
from .legacy_adapter import append_log, legacy_python


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Compare two standardized YOLO runs.")
    subparsers = parser.add_subparsers(dest="command", required=True)
    run_parser = subparsers.add_parser("run", help="Run one compare job.")
    run_parser.add_argument("--project", required=True)
    run_parser.add_argument("--episode", required=True)
    run_parser.add_argument("--left-run", required=True)
    run_parser.add_argument("--right-run", required=True)
    run_parser.add_argument("--left-label", required=True)
    run_parser.add_argument("--right-label", required=True)
    run_parser.add_argument("--layout", choices=["vertical_stack", "side_by_side"], default=None)
    return parser.parse_args(argv)


def load_compare_config() -> dict:
    return load_simple_yaml(get_project_root() / "configs" / "yolo_compare.yaml")


def resolve_run_dir(run_id: str) -> Path:
    return get_project_root() / "storage" / "runs" / run_id


def read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path: Path, payload: object) -> None:
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def find_one(pattern: str, root: Path) -> Path | None:
    matches = sorted(root.glob(pattern))
    return matches[0] if matches else None


def validate_run(run_id: str) -> tuple[dict, dict, Path, Path, list[str]]:
    errors: list[str] = []
    run_dir = resolve_run_dir(run_id)
    if not run_dir.is_dir():
        return {}, {}, Path(), Path(), [f"run directory missing: {run_dir}"]
    manifest_path = run_dir / "manifest.json"
    outputs_path = run_dir / "outputs.json"
    if not manifest_path.is_file():
        errors.append(f"manifest missing: {manifest_path}")
    if not outputs_path.is_file():
        errors.append(f"outputs missing: {outputs_path}")
    if errors:
        return {}, {}, Path(), Path(), errors
    manifest = read_json(manifest_path)
    outputs = read_json(outputs_path)
    yolo_dir = run_dir / "artifacts" / "yolo"
    preview = find_one("*preview*.mp4", yolo_dir)
    detections = find_one("*detections*.json", yolo_dir)
    if preview is None:
        errors.append(f"preview mp4 missing under {yolo_dir}")
    if detections is None:
        errors.append(f"detections json missing under {yolo_dir}")
    return manifest, outputs, preview or Path(), detections or Path(), errors


MEDIA_HELPER = r'''
import sys
import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

cmd = sys.argv[1]

def load_font(path_str, size):
    return ImageFont.truetype(path_str, size=size)

def rounded_text(draw, text, xy, font, opacity):
    bbox = draw.textbbox(xy, text, font=font)
    draw.rounded_rectangle((bbox[0]-12, bbox[1]-10, bbox[2]+12, bbox[3]+10), radius=10, fill=(0, 0, 0, int(255*opacity)))
    draw.text(xy, text, font=font, fill=(255, 255, 255, 255))

def fit_into(frame_bgr, max_width, max_height):
    h, w = frame_bgr.shape[:2]
    scale = min(max_width / w, max_height / h)
    new_w = max(1, int(round(w * scale)))
    new_h = max(1, int(round(h * scale)))
    return cv2.resize(frame_bgr, (new_w, new_h))

def render_card(frame_bgr, label, font_path, font_size, opacity, card_w, card_h, border=2):
    fitted = fit_into(frame_bgr, card_w - 24, card_h - 24)
    rgb = cv2.cvtColor(fitted, cv2.COLOR_BGR2RGB)
    img = Image.new("RGBA", (card_w, card_h), (8, 8, 8, 255))
    x = (card_w - fitted.shape[1]) // 2
    y = (card_h - fitted.shape[0]) // 2
    img.paste(Image.fromarray(rgb), (x, y))
    overlay = Image.new("RGBA", img.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)
    font = load_font(font_path, font_size)
    rounded_text(draw, label, (20, 20), font, opacity)
    draw.rounded_rectangle((1, 1, card_w - 2, card_h - 2), radius=12, outline=(255, 255, 255, 220), width=border)
    composed = Image.alpha_composite(img.convert("RGBA"), overlay)
    return cv2.cvtColor(np.asarray(composed.convert("RGB")), cv2.COLOR_RGB2BGR)

def render_vertical_frame(left, right, left_label, right_label, title, font_path, font_size, opacity, divider_width, canvas_w, canvas_h, title_bottom, top_card_top, top_card_bottom, bottom_card_top, bottom_card_bottom):
    canvas = np.zeros((canvas_h, canvas_w, 3), dtype=np.uint8)
    canvas[:] = (0, 0, 0)
    card_w = canvas_w - 48
    top_card_h = top_card_bottom - top_card_top
    bottom_card_h = bottom_card_bottom - bottom_card_top
    x = (canvas_w - card_w) // 2
    top_card = render_card(left, left_label, font_path, font_size, opacity, card_w, top_card_h)
    bottom_card = render_card(right, right_label, font_path, font_size, opacity, card_w, bottom_card_h)
    canvas[top_card_top:top_card_bottom, x:x+card_w] = top_card
    canvas[bottom_card_top:bottom_card_bottom, x:x+card_w] = bottom_card
    divider_y = (top_card_bottom + bottom_card_top) // 2
    canvas[divider_y:divider_y+divider_width, 40:canvas_w-40] = 255

    img = Image.fromarray(cv2.cvtColor(canvas, cv2.COLOR_BGR2RGB)).convert("RGBA")
    overlay = Image.new("RGBA", img.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)
    title_font = load_font(font_path, max(font_size + 8, 30))
    footer_font = load_font(font_path, max(font_size - 2, 20))
    rounded_text(draw, title, (40, 28), title_font, opacity)
    rounded_text(draw, "上下同步对比", (40, canvas_h - 110), footer_font, opacity)
    composed = Image.alpha_composite(img, overlay)
    return cv2.cvtColor(np.asarray(composed.convert("RGB")), cv2.COLOR_RGB2BGR)

def render_horizontal_frame(left, right, left_label, right_label, font_path, font_size, opacity, divider_width):
    left_h, left_w = left.shape[:2]
    right_h, right_w = right.shape[:2]
    height = max(left_h, right_h)
    if left_h != height:
        left = cv2.resize(left, (left_w, height))
    if right_h != height:
        right = cv2.resize(right, (right_w, height))
    left_card = render_card(left, left_label, font_path, font_size, opacity, left.shape[1], height)
    right_card = render_card(right, right_label, font_path, font_size, opacity, right.shape[1], height)
    divider = np.full((height, divider_width, 3), 255, dtype=np.uint8)
    return np.hstack([left_card, divider, right_card])

if cmd == "video":
    mode = sys.argv[2]
    left_video, right_video, out_video, left_label, right_label, title, font_path, font_size, opacity, divider_width, canvas_w, canvas_h, title_bottom, top_card_top, top_card_bottom, bottom_card_top, bottom_card_bottom = sys.argv[3:]
    font_size = int(font_size)
    opacity = float(opacity)
    divider_width = int(divider_width)
    canvas_w = int(canvas_w)
    canvas_h = int(canvas_h)
    title_bottom = int(title_bottom)
    top_card_top = int(top_card_top)
    top_card_bottom = int(top_card_bottom)
    bottom_card_top = int(bottom_card_top)
    bottom_card_bottom = int(bottom_card_bottom)
    left_cap = cv2.VideoCapture(left_video)
    right_cap = cv2.VideoCapture(right_video)
    if not left_cap.isOpened() or not right_cap.isOpened():
        raise SystemExit("failed to open input preview video")
    fps = left_cap.get(cv2.CAP_PROP_FPS) or right_cap.get(cv2.CAP_PROP_FPS) or 30.0
    if mode == "vertical":
        width = canvas_w
        height = canvas_h
    else:
        left_w = int(left_cap.get(cv2.CAP_PROP_FRAME_WIDTH))
        left_h = int(left_cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
        right_w = int(right_cap.get(cv2.CAP_PROP_FRAME_WIDTH))
        right_h = int(right_cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
        width = left_w + right_w + divider_width
        height = max(left_h, right_h)
    writer = cv2.VideoWriter(out_video, cv2.VideoWriter_fourcc(*"mp4v"), fps, (width, height))
    while True:
        ok_l, left = left_cap.read()
        ok_r, right = right_cap.read()
        if not ok_l or not ok_r:
            break
        if mode == "vertical":
            frame = render_vertical_frame(left, right, left_label, right_label, title, font_path, font_size, opacity, divider_width, canvas_w, canvas_h, title_bottom, top_card_top, top_card_bottom, bottom_card_top, bottom_card_bottom)
        else:
            frame = render_horizontal_frame(left, right, left_label, right_label, font_path, font_size, opacity, divider_width)
        writer.write(frame)
    left_cap.release()
    right_cap.release()
    writer.release()
elif cmd == "frame":
    video_path, frame_index, out_path = sys.argv[2:]
    frame_index = int(frame_index)
    cap = cv2.VideoCapture(video_path)
    cap.set(cv2.CAP_PROP_POS_FRAMES, frame_index)
    ok, frame = cap.read()
    cap.release()
    if not ok:
        raise SystemExit(f"failed to extract frame {frame_index}")
    cv2.imwrite(out_path, frame)
elif cmd == "image":
    mode = sys.argv[2]
    left_image, right_image, out_image, left_label, right_label, title, font_path, font_size, opacity, divider_width, canvas_w, canvas_h, title_bottom, top_card_top, top_card_bottom, bottom_card_top, bottom_card_bottom = sys.argv[3:]
    font_size = int(font_size)
    opacity = float(opacity)
    divider_width = int(divider_width)
    canvas_w = int(canvas_w)
    canvas_h = int(canvas_h)
    title_bottom = int(title_bottom)
    top_card_top = int(top_card_top)
    top_card_bottom = int(top_card_bottom)
    bottom_card_top = int(bottom_card_top)
    bottom_card_bottom = int(bottom_card_bottom)
    left = cv2.imread(left_image)
    right = cv2.imread(right_image)
    if left is None or right is None:
        raise SystemExit("failed to read evidence image")
    if mode == "vertical":
        frame = render_vertical_frame(left, right, left_label, right_label, title, font_path, font_size, opacity, divider_width, canvas_w, canvas_h, title_bottom, top_card_top, top_card_bottom, bottom_card_top, bottom_card_bottom)
    else:
        frame = render_horizontal_frame(left, right, left_label, right_label, font_path, font_size, opacity, divider_width)
    cv2.imwrite(out_image, frame)
else:
    raise SystemExit(f"unknown command: {cmd}")
'''


def run_media_helper(args: list[str], work_dir: Path) -> None:
    helper = work_dir / "_compare_media_helper.py"
    helper.write_text(MEDIA_HELPER, encoding="utf-8")
    cmd = [str(legacy_python()), str(helper), *args]
    subprocess.run(cmd, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)


def media_args(config: dict, left_label: str, right_label: str) -> list[str]:
    font_path = get_project_root() / str(config.get("label_font", "assets/fonts/SourceHanSansSC-Regular.otf"))
    return [
        left_label,
        right_label,
        "同一段视频对比",
        str(font_path),
        str(int(config.get("label_fontsize", 24))),
        str(float(config.get("label_box_opacity", 0.55))),
        str(int(config.get("divider_width", 4))),
        str(int(config.get("vertical_canvas_width", 1080))),
        str(int(config.get("vertical_canvas_height", 1920))),
        str(int(config.get("vertical_title_bottom", 120))),
        str(int(config.get("vertical_top_card_top", 150))),
        str(int(config.get("vertical_top_card_bottom", 780))),
        str(int(config.get("vertical_bottom_card_top", 940))),
        str(int(config.get("vertical_bottom_card_bottom", 1570))),
    ]


def make_vertical_stack(left_preview: Path, right_preview: Path, out_path: Path, left_label: str, right_label: str, config: dict, work_dir: Path) -> None:
    run_media_helper(
        ["video", "vertical", str(left_preview), str(right_preview), str(out_path), *media_args(config, left_label, right_label)],
        work_dir,
    )


def make_side_by_side(left_preview: Path, right_preview: Path, out_path: Path, left_label: str, right_label: str, config: dict, work_dir: Path) -> None:
    run_media_helper(
        ["video", "horizontal", str(left_preview), str(right_preview), str(out_path), *media_args(config, left_label, right_label)],
        work_dir,
    )


def extract_frame(video_path: Path, frame_index: int, out_path: Path, work_dir: Path) -> None:
    run_media_helper(["frame", str(video_path), str(frame_index), str(out_path)], work_dir)


def make_vertical_stack_image(left_image: Path, right_image: Path, out_path: Path, work_dir: Path, config: dict, left_label: str, right_label: str) -> None:
    run_media_helper(
        ["image", "vertical", str(left_image), str(right_image), str(out_path), *media_args(config, left_label, right_label)],
        work_dir,
    )


def make_side_by_side_image(left_image: Path, right_image: Path, out_path: Path, work_dir: Path, config: dict, left_label: str, right_label: str) -> None:
    run_media_helper(
        ["image", "horizontal", str(left_image), str(right_image), str(out_path), *media_args(config, left_label, right_label)],
        work_dir,
    )


def build_compare_summary(path: Path, *, left_manifest: dict, right_manifest: dict, input_video: str, left_label: str, right_label: str, metrics: dict, evidence_dir: Path) -> None:
    top = metrics.get("top_diff_frames", [])
    lines = [
        "# Compare Summary",
        "",
        f"- 对比对象: `{left_manifest.get('run_id')}` vs `{right_manifest.get('run_id')}`",
        f"- 输入视频: `{input_video}`",
        f"- 左侧模型/任务: `{left_manifest.get('inputs', {}).get('model_key', 'manual')}` / `{left_manifest.get('inputs', {}).get('task_key', left_manifest.get('task'))}`",
        f"- 右侧模型/任务: `{right_manifest.get('inputs', {}).get('model_key', 'manual')}` / `{right_manifest.get('inputs', {}).get('task_key', right_manifest.get('task'))}`",
        f"- 总帧数: `{metrics.get('total_frames_compared')}`",
        f"- 左侧检测框总数: `{metrics.get('left_total_detections')}`",
        f"- 右侧检测框总数: `{metrics.get('right_total_detections')}`",
        f"- 主视频输出: `vertical_stack_compare.mp4`",
        f"- 技术预览: `side_by_side_compare_landscape.mp4`",
        f"- 抖音剪辑建议: 优先使用 `vertical_stack_compare.mp4`",
        "",
        "## 差异最大的片段",
        "",
    ]
    for item in top[:5]:
        lines.append(
            f"- frame `{item['frame_index']}` @ `{item['timestamp']}`s: left={item['left_box_count']}, right={item['right_box_count']}, reason={item['diff_reason']}"
        )
    lines.extend(
        [
            "",
            "## 可用于短视频的证据帧",
            "",
            f"- 证据帧目录: `{evidence_dir}`（竖屏上下对比）",
            "",
            "## 初步结论",
            "",
            (
                f"- 左侧 `{left_label}` 与右侧 `{right_label}` 在检测行为上存在明显差异，"
                f"尤其体现在 `frames_with_large_diff={metrics.get('frames_with_large_diff')}`。"
            ),
            "- 注意：这不是准确率评测，只是检测行为对比。",
        ]
    )
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def build_compare_report(path: Path, *, compare_run_id: str, left_manifest: dict, right_manifest: dict, validation_notes: list[str], outputs: dict, metrics: dict, evidence_files: list[str], success: bool, failure_reason: str | None) -> None:
    lines = [
        "# Compare Report",
        "",
        f"- compare_run_id: `{compare_run_id}`",
        f"- left_run_id: `{left_manifest.get('run_id')}`",
        f"- right_run_id: `{right_manifest.get('run_id')}`",
        f"- left task / model: `{left_manifest.get('inputs', {}).get('task_key', left_manifest.get('task'))}` / `{left_manifest.get('inputs', {}).get('model_key', 'manual')}`",
        f"- right task / model: `{right_manifest.get('inputs', {}).get('task_key', right_manifest.get('task'))}` / `{right_manifest.get('inputs', {}).get('model_key', 'manual')}`",
        "",
        "## Input Validation",
        "",
    ]
    for note in validation_notes:
        lines.append(f"- {note}")
    lines.extend(["", "## Output Files", ""])
    for key, value in outputs.items():
        lines.append(f"- `{key}`: `{value}`")
    lines.extend(
        [
            "",
            "## Metrics Summary",
            "",
            f"- left_total_detections: `{metrics.get('left_total_detections')}`",
            f"- right_total_detections: `{metrics.get('right_total_detections')}`",
            f"- frames_left_more_than_right: `{metrics.get('frames_left_more_than_right')}`",
            f"- frames_right_more_than_left: `{metrics.get('frames_right_more_than_left')}`",
            f"- frames_with_large_diff: `{metrics.get('frames_with_large_diff')}`",
            "",
            "## Evidence Frames",
            "",
        ]
    )
    for item in evidence_files:
        lines.append(f"- `{item}`")
    lines.extend(["", "## Result", "", f"- success: `{'yes' if success else 'no'}`"])
    if failure_reason:
        lines.append(f"- failure_reason: {failure_reason}")
    lines.append("- next_step: Review compare metrics and vertical evidence frames before moving into quality optimization.")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    if args.command != "run":
        raise SystemExit(f"Unsupported command: {args.command}")

    left_manifest, _, left_preview, left_detections, left_errors = validate_run(args.left_run)
    right_manifest, _, right_preview, right_detections, right_errors = validate_run(args.right_run)
    compare_task = f"compare_{left_manifest.get('task', args.left_run)}_vs_{right_manifest.get('task', args.right_run)}"
    context = create_run(project=args.project, episode=args.episode, workflow="yolo_compare", task=compare_task)
    log_path = context.run_dir / "log.txt"
    append_log(log_path, f"compare_runner started: {context.run_id}")

    compare_dir = ensure_dir(context.run_dir / "artifacts" / "compare")
    reports_dir = ensure_dir(context.run_dir / "reports")
    evidence_dir = ensure_dir(compare_dir / "selected_evidence_frames")
    summary_path = compare_dir / "compare_summary.md"
    metrics_path = compare_dir / "compare_metrics.json"
    frame_diff_path = compare_dir / "frame_diff_index.json"
    vertical_stack_path = compare_dir / "vertical_stack_compare.mp4"
    side_by_side_path = compare_dir / "side_by_side_compare_landscape.mp4"
    report_path = reports_dir / "compare_report.md"
    compare_config = load_compare_config()
    layout = args.layout or str(compare_config.get("default_layout", "vertical_stack"))

    validation_notes = [
        f"left_run exists: {'yes' if not left_errors else 'no'}",
        f"right_run exists: {'yes' if not right_errors else 'no'}",
    ]
    failure_reason: str | None = None
    success = False

    if left_errors or right_errors:
        failure_reason = "; ".join(left_errors + right_errors)
    else:
        left_input = left_manifest.get("inputs", {}).get("input_video")
        right_input = right_manifest.get("inputs", {}).get("input_video")
        validation_notes.append(f"left input video: `{left_input}`")
        validation_notes.append(f"right input video: `{right_input}`")
        if left_input != right_input:
            failure_reason = f"input_video mismatch: left={left_input}, right={right_input}"

    inputs_payload = {
        "left_run": args.left_run,
        "right_run": args.right_run,
        "left_label": args.left_label,
        "right_label": args.right_label,
        "layout": layout,
    }
    outputs_payload = {
        "primary_compare_video": str(vertical_stack_path if layout == "vertical_stack" else side_by_side_path),
        "vertical_stack_compare": str(vertical_stack_path),
        "side_by_side_compare_landscape": str(side_by_side_path),
        "compare_metrics": str(metrics_path),
        "compare_summary": str(summary_path),
        "frame_diff_index": str(frame_diff_path),
        "selected_evidence_frames": str(evidence_dir),
    }
    write_json(context.run_dir / "inputs.json", inputs_payload)
    write_json(context.run_dir / "outputs.json", outputs_payload)

    manifest = {
        "run_id": context.run_id,
        "project": context.project,
        "episode": context.episode,
        "workflow": "yolo_compare",
        "task": compare_task,
        "status": "running",
        "created_at": left_manifest.get("created_at") or right_manifest.get("created_at") or "",
        "inputs": inputs_payload,
        "outputs": outputs_payload,
        "artifacts": [],
        "reports": [str(report_path)],
    }
    write_json(context.run_dir / "manifest.json", manifest)

    metrics: dict = {}
    evidence_files: list[str] = []
    if failure_reason is None:
        left_report = read_json(left_detections)
        right_report = read_json(right_detections)
        left_counts = list(left_report.get("per_frame_detection_counts", []))
        right_counts = list(right_report.get("per_frame_detection_counts", []))
        fps = float(left_report.get("fps", 0.0) or 30.0)
        metrics, frame_rows = summarize_metrics(
            left_run_id=args.left_run,
            right_run_id=args.right_run,
            left_counts=left_counts,
            right_counts=right_counts,
            fps=fps,
            large_diff_threshold=int(compare_config.get("large_diff_threshold", 2)),
        )
        write_json(metrics_path, metrics)
        write_json(frame_diff_path, [asdict(row) for row in frame_rows])
        append_log(log_path, f"metrics written: {metrics_path}")

        make_vertical_stack(left_preview, right_preview, vertical_stack_path, args.left_label, args.right_label, compare_config, context.run_dir / "work")
        append_log(log_path, f"vertical_stack video written: {vertical_stack_path}")
        make_side_by_side(left_preview, right_preview, side_by_side_path, args.left_label, args.right_label, compare_config, context.run_dir / "work")
        append_log(log_path, f"side_by_side landscape video written: {side_by_side_path}")

        top_evidence = sorted(frame_rows, key=lambda item: (-item.diff_count, item.frame_index))[: int(compare_config.get("top_evidence_frames", 10))]
        for seq, row in enumerate(top_evidence, start=1):
            base = evidence_dir / f"frame_{seq:06d}"
            left_png = Path(str(base) + "_left.png")
            right_png = Path(str(base) + "_right.png")
            side_by_side_png = Path(str(base) + "_side_by_side.png")
            compare_png = Path(str(base) + "_vertical_stack.png")
            meta_json = Path(str(base) + "_meta.json")
            extract_frame(left_preview, row.frame_index, left_png, context.run_dir / "work")
            extract_frame(right_preview, row.frame_index, right_png, context.run_dir / "work")
            make_side_by_side_image(left_png, right_png, side_by_side_png, context.run_dir / "work", compare_config, args.left_label, args.right_label)
            make_vertical_stack_image(left_png, right_png, compare_png, context.run_dir / "work", compare_config, args.left_label, args.right_label)
            write_json(
                meta_json,
                {
                    "frame_index": row.frame_index,
                    "timestamp": round(row.timestamp, 3),
                    "left_box_count": row.left_box_count,
                    "right_box_count": row.right_box_count,
                    "diff_reason": row.diff_reason,
                    "why_selected": f"top diff frame with diff_count={row.diff_count}",
                },
            )
            evidence_files.extend(
                [
                    str(left_png.relative_to(context.run_dir)),
                    str(right_png.relative_to(context.run_dir)),
                    str(side_by_side_png.relative_to(context.run_dir)),
                    str(compare_png.relative_to(context.run_dir)),
                    str(meta_json.relative_to(context.run_dir)),
                ]
            )
        build_compare_summary(
            summary_path,
            left_manifest=left_manifest,
            right_manifest=right_manifest,
            input_video=left_manifest.get("inputs", {}).get("input_video", ""),
            left_label=args.left_label,
            right_label=args.right_label,
            metrics=metrics,
            evidence_dir=evidence_dir,
        )
        success = True
    else:
        write_json(metrics_path, {})
        write_json(frame_diff_path, [])
        summary_path.write_text("# Compare Summary\n\nComparison failed before metrics generation.\n", encoding="utf-8")

    build_compare_report(
        report_path,
        compare_run_id=context.run_id,
        left_manifest=left_manifest,
        right_manifest=right_manifest,
        validation_notes=validation_notes,
        outputs=outputs_payload,
        metrics=metrics,
        evidence_files=evidence_files,
        success=success,
        failure_reason=failure_reason,
    )

    manifest = read_json(context.run_dir / "manifest.json")
    manifest["status"] = "success" if success else "failed"
    if failure_reason:
        manifest["failure_reason"] = failure_reason
    manifest["artifacts"] = [
        str(vertical_stack_path),
        str(side_by_side_path),
        str(metrics_path),
        str(summary_path),
        str(frame_diff_path),
        str(evidence_dir),
    ]
    manifest["reports"] = [str(report_path)]
    write_json(context.run_dir / "manifest.json", manifest)
    print(json.dumps({"compare_run_id": context.run_id, "run_dir": str(context.run_dir), "status": manifest["status"]}, ensure_ascii=False, indent=2))
    return 0 if success else 1


if __name__ == "__main__":
    raise SystemExit(main())
