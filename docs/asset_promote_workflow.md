# Asset Promote Workflow

`asset_promoter` 用来把一个已经成功的 workflow run 产物提升为 episode 可复用资产。

## Why

后续的 TTS、字幕、剪辑、真人口播、素材混剪 workflow 不应该直接读取 `storage/runs/...` 猜路径。

它们应该读取：

- `projects/{project}/episodes/{episode}/assets.yaml`

这样 episode 才是稳定的资产入口，workflow run 只是过程账本。

## Promote Command

```bash
python -m modules.pipeline.asset_promoter promote \
  --project delta_yolo \
  --episode ep03 \
  --workflow-run-id 20260522_170924_delta_yolo_ep03_workflow_delta_yolo_compare
```

或者：

```bash
python -m modules.pipeline.asset_promoter promote \
  --project delta_yolo \
  --episode ep03 \
  --workflow delta_yolo_compare \
  --latest-success
```

## Promote Result

YOLO compare 资产会复制到：

- `storage/library/generated/clips/yolo/{project}/{episode}/{workflow_run_id}/`

并更新：

- `projects/{project}/episodes/{episode}/assets.yaml`

新增 `selected_assets`，供后续 workflow 读取。
