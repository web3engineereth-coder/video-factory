# edit_lab

剪辑工作流模块。当前实现 workflow contract check，不实际渲染视频。

## 两种模式

| mode | 依赖资产 | 状态 |
|---|---|---|
| `preview_no_tts` | `yolo_compare_video` | ✅ ep03 assets ready |
| `final_with_voice` | `yolo_compare_video` + `voiceover_audio` + `subtitle_ass` | 🔶 blocked（缺 TTS/字幕） |

## CLI

```bash
# contract check — preview 模式
uv run python -m modules.edit_lab.edit_runner run \
  --project delta_yolo --episode ep03 --mode preview_no_tts

# contract check — final 模式（当前 blocked）
uv run python -m modules.edit_lab.edit_runner run \
  --project delta_yolo --episode ep03 --mode final_with_voice

# validate workflow
uv run python -m modules.pipeline.workflow_planner validate \
  --project delta_yolo --episode ep03 --workflow delta_yolo_edit_preview

uv run python -m modules.pipeline.workflow_planner validate \
  --project delta_yolo --episode ep03 --workflow delta_yolo_edit_final
```

## 禁止事项

- 不允许生成假 edit_preview.mp4 / final_draft.mp4
- 不允许 mock/test/demo/rejected 文件进入 edit 输入
- 不允许直接读取 storage/runs 路径，必须通过 assets.yaml
- 不允许在 voiceover_audio / subtitle_ass 缺失时生成 final 版本
