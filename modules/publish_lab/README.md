# publish_lab

发布/导出工作流模块。当前实现 workflow contract check，不实际 export 文件到 storage/exports。

## 两种模式

| mode | workflow | 依赖资产 | 状态 |
|---|---|---|---|
| `export_preview` | `delta_yolo_export_preview` | `yolo_compare_video` | ✅ ep03 assets ready |
| `export_final` | `delta_yolo_export_final` | `final_draft_video` + `publish_note` | 🔶 blocked |

## CLI

```bash
# contract check — export_preview
uv run python -m modules.publish_lab.publish_runner run \
  --project delta_yolo --episode ep03 --mode export_preview

# contract check — export_final（当前 blocked）
uv run python -m modules.publish_lab.publish_runner run \
  --project delta_yolo --episode ep03 --mode export_final

# validate workflow
uv run python -m modules.pipeline.workflow_planner validate \
  --project delta_yolo --episode ep03 --workflow delta_yolo_export_preview

uv run python -m modules.pipeline.workflow_planner validate \
  --project delta_yolo --episode ep03 --workflow delta_yolo_export_final
```

## 禁止事项

- 不允许复制文件到 `storage/exports`
- 不允许生成假 `final_compare_preview.mp4` / `final_hardsub.mp4`
- 不允许 mock/test/demo/rejected 文件进入 publish 输入
- 不允许在 final_draft_video / publish_note 缺失时执行 export_final
- 不允许直接读取 `storage/runs`，必须通过 `assets.yaml`
