from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

from common import OUTPUT_DIR, project_path


DEFAULT_TRANSCRIPT = OUTPUT_DIR / "raw01.txt"
DEFAULT_PLAN = OUTPUT_DIR / "content_plan.json"

HOOK_KEYWORDS = ["错觉", "以为", "其实", "不是", "真正", "赚钱", "亏", "牛市", "自由", "风险", "普通人"]
QUOTE_KEYWORDS = ["不是", "而是", "真正", "本质", "长期", "系统", "选择", "代价", "认知"]


def split_sentences(text: str) -> list[str]:
    text = re.sub(r"\s+", "", text)
    parts = re.split(r"(?<=[。！？!?])", text)
    sentences = [part.strip("，,。！？!?；;：: ") for part in parts if part.strip("，,。！？!?；;：: ")]
    if len(sentences) <= 1:
        sentences = [item.strip() for item in re.split(r"[，,。！？!?；;\n]+", text) if item.strip()]
    return sentences


def score_sentence(sentence: str, keywords: list[str]) -> int:
    score = 0
    length = len(sentence)
    for keyword in keywords:
        if keyword in sentence:
            score += 6
    if 12 <= length <= 36:
        score += 8
    elif 8 <= length <= 48:
        score += 4
    if "?" in sentence or "？" in sentence:
        score += 4
    if "Web3" in sentence or "web3" in sentence:
        score += 3
    return score


def pick_best(sentences: list[str], keywords: list[str], fallback: str) -> str:
    if not sentences:
        return fallback
    return max(sentences, key=lambda sentence: score_sentence(sentence, keywords))[:48]


def make_title(hook: str, transcript: str) -> str:
    if "错觉" in hook:
        title = hook
    elif "赚钱" in transcript:
        title = "你以为你在赚钱"
    elif "自由" in transcript:
        title = "你以为你在追求自由"
    else:
        title = "Web3 经典错觉"
    title = re.sub(r"^[但可所以就是]+", "", title)
    return title[:18]


def make_subtitle(transcript: str) -> str:
    if "牛市" in transcript:
        return "牛市会放大欲望，也会放大误判"
    if "合约" in transcript or "杠杆" in transcript:
        return "高收益背后，是更快的归零速度"
    if "项目" in transcript:
        return "别把叙事，当成确定性"
    return "别把波动，当成能力"


def make_structure(sentences: list[str]) -> list[str]:
    return [
        "开场用最强反差句建立问题",
        "解释这个错觉为什么会出现",
        "给出一个 Web3 场景里的具体表现",
        "指出真正的风险或成本",
        "用金句收束，留下可转发观点",
    ]


def analyze(transcript: str) -> dict[str, object]:
    sentences = split_sentences(transcript)
    hook = pick_best(sentences[:8] or sentences, HOOK_KEYWORDS, "你以为你在参与 Web3，其实你只是在参与自己的错觉")
    quote = pick_best(sentences, QUOTE_KEYWORDS, hook)
    title = make_title(hook, transcript)
    subtitle = make_subtitle(transcript)
    return {
        "hook": hook,
        "title": title,
        "subtitle": subtitle,
        "quote": quote,
        "structure": make_structure(sentences),
    }


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Analyze transcript for Web3 classic illusion short video.")
    parser.add_argument("--transcript", type=Path, default=DEFAULT_TRANSCRIPT)
    parser.add_argument("--output", type=Path, default=DEFAULT_PLAN)
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    transcript_path = project_path(args.transcript)
    output_path = project_path(args.output)
    if not transcript_path.exists():
        raise SystemExit(f"Transcript not found: {transcript_path}")

    plan = analyze(transcript_path.read_text(encoding="utf-8"))
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(plan, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Wrote {output_path}")


if __name__ == "__main__":
    main()
