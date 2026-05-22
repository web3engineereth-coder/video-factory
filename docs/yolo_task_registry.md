# YOLO Task Registry

本文件说明为什么 `YOLO` 产线需要模型注册和任务注册。

## 1. 为什么需要 model registry

如果每次运行都手动传模型路径，系统会有几个问题：

- 模型路径容易写错
- 同一个模型可能被不同人用不同名字调用
- 后续很难做批量评测和对照
- 报告中很难稳定记录“到底用了哪一个模型”

因此需要 `configs/yolo_models.yaml` 作为统一模型登记表。

## 2. 为什么需要 task registry

同样的模型可以对应多种标准任务，例如：

- 只做 detect
- 做 track
- 用不同阈值
- 用不同输出前缀

如果没有 `task registry`，这些评测条件会散落在命令行里，难以复现。

因此需要 `configs/yolo_tasks.yaml` 作为统一任务登记表。

## 3. `pretrained_coco_eval` 是什么

`pretrained_coco_eval` 是当前最基础的标准评测任务：

- 使用 `pretrained_yolov8n_coco`
- 任务类型是 `predict_video`
- 主要用于 person baseline
- 输出前缀是 `pretrained_coco`

它的目标不是识别敌我，而是建立一个稳定可复现的基线任务。

## 4. `player_v1_eval` 是什么

`player_v1_eval` 使用 `player_v1` 模型配置：

- 任务类型是 `predict_video`
- 输出前缀是 `player_v1`
- 用于接入自训练 player 模型的评测任务

如果模型文件不存在，系统不会伪造结果，而是生成 failed run 和 missing report。

## 5. `track_eval` 是什么

`track_eval` 是带 tracker 参数的任务模板，例如：

- `pretrained_coco_track_eval`
- `player_v1_track_eval`

这类任务描述的是“应该如何评测”，不代表 legacy adapter 当前已经完整支持 tracking。

当前阶段它们先作为标准任务定义存在，后续再补 tracking 适配器。

## 6. 如何新增 `player_v2`

步骤：

1. 把新模型文件放到约定路径
2. 在 `configs/yolo_models.yaml` 新增一个模型项
3. 写清楚：
   - `name`
   - `type`
   - `framework`
   - `task`
   - `model_path`
   - `label_type`
   - `classes`
   - `status`
   - `description`
4. 在 `configs/yolo_tasks.yaml` 中新增对应任务

## 7. 如何新增 YOLO11

做法和新增 `player_v2` 一样：

1. 先登记模型
2. 再登记任务
3. 保持 task 参数明确
4. 让评测任务可复现

核心原则是：

- 先注册
- 再执行
- 不直接把实验参数散落在命令行

## 8. 如何运行一次标准评测任务

```bash
python -m modules.yolo_lab.yolo_runner run \
  --project delta_yolo \
  --episode ep03 \
  --task-key pretrained_coco_eval \
  --input-video delta-yolo-analysis/input/video_01.mp4
```

## 9. 输出产物在哪里

标准输出位置：

```text
storage/runs/{run_id}/artifacts/yolo/
```

报告位置：

```text
storage/runs/{run_id}/reports/yolo_report.md
```

运行记录位置：

```text
storage/runs/{run_id}/manifest.json
storage/runs/{run_id}/inputs.json
storage/runs/{run_id}/outputs.json
storage/runs/{run_id}/log.txt
```

## 10. 为什么不允许直接从 `delta-yolo-analysis/output` 拿结果

因为 legacy output 有几个问题：

- 文件很多，命名不统一
- 中间产物和候选成片混在一起
- 不知道是哪次运行生成的
- 不知道用了哪个模型和参数
- 很难接入后续 Web 后端

新的标准 run 目录解决的就是这些问题：

- 每次运行有唯一 `run_id`
- 输入输出有记录
- 报告有记录
- artifact 有固定位置
- 后续可以做 compare runner、批量评测和前端展示
