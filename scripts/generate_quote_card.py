from __future__ import annotations

import argparse
import json
from pathlib import Path

from PIL import ImageDraw

from common import OUTPUT_DIR, VIDEO_SIZE, draw_multiline, load_font, project_path, save_png_as_video, vertical_gradient, wrap_text


DEFAULT_PLAN = OUTPUT_DIR / "content_plan.json"
DEFAULT_OUTPUT = OUTPUT_DIR / "quote_card01.mp4"


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Generate 2-second quote card.")
    parser.add_argument("--plan", type=Path, default=DEFAULT_PLAN)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    plan = json.loads(project_path(args.plan).read_text(encoding="utf-8"))
    quote = str(plan.get("quote", "别把波动，当成能力"))
    image = vertical_gradient(VIDEO_SIZE, (12, 18, 26), (25, 31, 39))
    draw = ImageDraw.Draw(image)
    quote_font = load_font("cn", 72)
    label_font = load_font("mono", 28)
    draw.text((82, 312), "QUOTE CARD", font=label_font, fill=(116, 196, 210))
    lines = wrap_text(draw, quote, quote_font, 840)[:6]
    draw_multiline(draw, (80, 610), lines, quote_font, (255, 255, 255), 28)
    draw.text((82, 1540), "沈柳名｜inlook", font=load_font("cn", 34), fill=(188, 202, 214))
    temp = project_path(args.output).with_suffix(".png")
    temp.parent.mkdir(parents=True, exist_ok=True)
    image.save(temp)
    save_png_as_video(temp, project_path(args.output), 2.0)
    temp.unlink(missing_ok=True)
    print(f"Wrote {project_path(args.output)}")


if __name__ == "__main__":
    main()
