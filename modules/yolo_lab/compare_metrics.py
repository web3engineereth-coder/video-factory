from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class FrameDiff:
    frame_index: int
    timestamp: float
    left_box_count: int
    right_box_count: int
    diff_count: int
    left_boxes: list
    right_boxes: list
    diff_reason: str


def classify_diff_reason(left_count: int, right_count: int, large_diff_threshold: int) -> str:
    if left_count == 0 and right_count == 0:
        return "both_empty"
    if abs(left_count - right_count) >= large_diff_threshold:
        return "large_diff"
    if left_count > right_count:
        return "left_more"
    if right_count > left_count:
        return "right_more"
    if left_count > 0 and right_count > 0:
        return "both_detected"
    return "unknown"


def build_frame_diff_index(
    *,
    left_counts: list[int],
    right_counts: list[int],
    fps: float,
    large_diff_threshold: int,
) -> list[FrameDiff]:
    total = min(len(left_counts), len(right_counts))
    rows: list[FrameDiff] = []
    for frame_index in range(total):
        left_count = int(left_counts[frame_index])
        right_count = int(right_counts[frame_index])
        diff = abs(left_count - right_count)
        rows.append(
            FrameDiff(
                frame_index=frame_index,
                timestamp=frame_index / fps if fps > 0 else 0.0,
                left_box_count=left_count,
                right_box_count=right_count,
                diff_count=diff,
                left_boxes=[],
                right_boxes=[],
                diff_reason=classify_diff_reason(left_count, right_count, large_diff_threshold),
            )
        )
    return rows


def summarize_metrics(
    *,
    left_run_id: str,
    right_run_id: str,
    left_counts: list[int],
    right_counts: list[int],
    fps: float,
    large_diff_threshold: int,
) -> tuple[dict, list[FrameDiff]]:
    frame_rows = build_frame_diff_index(
        left_counts=left_counts,
        right_counts=right_counts,
        fps=fps,
        large_diff_threshold=large_diff_threshold,
    )
    total = len(frame_rows)
    left_total = sum(left_counts[:total])
    right_total = sum(right_counts[:total])
    frames_left_more = sum(1 for row in frame_rows if row.left_box_count > row.right_box_count)
    frames_right_more = sum(1 for row in frame_rows if row.right_box_count > row.left_box_count)
    frames_both_empty = sum(1 for row in frame_rows if row.diff_reason == "both_empty")
    frames_both_detected = sum(1 for row in frame_rows if row.left_box_count > 0 and row.right_box_count > 0)
    frames_with_large_diff = sum(1 for row in frame_rows if row.diff_reason == "large_diff")
    top_diff_frames = [
        {
            "frame_index": row.frame_index,
            "timestamp": round(row.timestamp, 3),
            "left_box_count": row.left_box_count,
            "right_box_count": row.right_box_count,
            "diff_count": row.diff_count,
            "diff_reason": row.diff_reason,
        }
        for row in sorted(frame_rows, key=lambda item: (-item.diff_count, item.frame_index))[:10]
    ]
    metrics = {
        "left_run_id": left_run_id,
        "right_run_id": right_run_id,
        "left_total_detections": left_total,
        "right_total_detections": right_total,
        "left_avg_boxes_per_frame": round(left_total / total, 6) if total else 0.0,
        "right_avg_boxes_per_frame": round(right_total / total, 6) if total else 0.0,
        "frames_left_more_than_right": frames_left_more,
        "frames_right_more_than_left": frames_right_more,
        "frames_both_empty": frames_both_empty,
        "frames_both_detected": frames_both_detected,
        "frames_with_large_diff": frames_with_large_diff,
        "top_diff_frames": top_diff_frames,
        "total_frames_compared": total,
        "fps": fps,
    }
    return metrics, frame_rows
