# Workflow Resume / Reuse

`workflow_runner` 现在支持三种运行方式：

- `run`
  正常创建一个新的 workflow run，并执行配置中的 step。
- `run --reuse-existing`
  优先复用已经成功的 child run；只有找不到可复用结果时才重新执行。
- `resume`
  针对一个已有 workflow run，从失败或未完成的 step 继续执行。

## Reuse 判断

`yolo_task` 复用条件：

- `project` 一致
- `episode` 一致
- `task_key` 一致
- `input_video` 一致
- `model_key` 一致
- 标准输出文件存在

`yolo_compare` 复用条件：

- `project` 一致
- `episode` 一致
- `left_run` 一致
- `right_run` 一致
- `layout` 一致
- `left_label` / `right_label` 一致
- 标准输出文件存在

## Resume 命令

```bash
python -m modules.pipeline.workflow_runner resume \
  --workflow-run-id 20260522_170924_delta_yolo_ep03_workflow_delta_yolo_compare
```

默认会更新原 workflow run，不会创建新的 `workflow_run_id`。

如果需要基于原状态派生一个新 workflow run：

```bash
python -m modules.pipeline.workflow_runner resume \
  --workflow-run-id 20260522_170924_delta_yolo_ep03_workflow_delta_yolo_compare \
  --new-run
```

## Inspect 命令

```bash
python -m modules.pipeline.workflow_inspector inspect \
  --workflow-run-id 20260522_170924_delta_yolo_ep03_workflow_delta_yolo_compare
```

inspect 会输出：

- 每个 step 的状态
- child run 绑定情况
- 关键产物是否存在
- workflow 是否可以 resume
- workflow 是否可以进入下一阶段

同时生成：

- `storage/runs/{workflow_run_id}/reports/workflow_inspect_report.md`
