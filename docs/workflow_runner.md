# Workflow Runner

`workflow_runner` 用于把已经跑通的标准能力组装成一个可重复执行的工作流。

当前阶段只接入：

- `delta_yolo_compare`

工作流执行时会：

1. 读取 `episode.yaml`
2. 读取 `assets.yaml`
3. 读取 `workflow.yaml`
4. 读取 `configs/workflows/*.yaml`
5. 创建一个 workflow run
6. 顺序执行 child runs
7. 记录 `child_runs.json`
8. 记录 `workflow_state.json`
9. 生成 `workflow_report.md`

## 示例命令

```bash
python -m modules.pipeline.workflow_runner run \
  --project delta_yolo \
  --episode ep03 \
  --workflow delta_yolo_compare
```

## 当前工作流内容

`delta_yolo_compare` 当前包含三步：

1. `pretrained_coco_eval`
2. `player_v1_eval`
3. `compare_vertical`

## 输出

workflow run 只负责编排和记录，不会发布到 `storage/exports/`。
