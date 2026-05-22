# subtitle_lab

字幕生成工作流模块。

## 功能定位

subtitle_lab 是 web3-video-factory 的字幕生产能力层，负责：

1. 读取已登记的 voiceover_audio 和 voiceover_script
2. 通过脚本对齐算法生成 .srt / .ass 字幕文件
3. 写入标准 run 目录（manifest / inputs / outputs / log / report）
4. 由 asset_promoter 把字幕资产入库到 episode assets.yaml

## 当前状态

- 框架完整，字幕生成 blocked，原因：
  - voiceover_audio 尚未生成（GPT-SoVITS 未启动）
  - 字幕对齐引擎 `script_alignment` 实现待接入

## CLI

```bash
# 检查前置条件
uv run python -m modules.pipeline.workflow_planner validate \
  --project delta_yolo --episode ep03 --workflow delta_yolo_subtitle

# 查看执行计划
uv run python -m modules.pipeline.workflow_planner plan \
  --project delta_yolo --episode ep03 --workflow delta_yolo_subtitle

# 执行（当 voiceover_audio 就绪后）
uv run python -m modules.subtitle_lab.subtitle_runner run \
  --project delta_yolo --episode ep03
```

## 依赖

- `voiceover_audio`：来自 TTS workflow 产物，必须已入库到 assets.yaml
- `voiceover_script`：来自 TTS workflow，脚本文本文件
- `configs/subtitle_pipeline.yaml`：字幕参数配置

## 禁止事项

- 不允许 mock/test/demo/rejected 文件进入正式字幕资产
- 不允许在 voiceover_audio 不存在时伪造 subtitles.srt / subtitles.ass
- 不允许直接写入 storage/exports，必须先经过 asset_promoter 入库
