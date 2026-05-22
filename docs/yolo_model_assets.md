# YOLO Model Assets

YOLO 模型资产和普通视频产物不同。

视频、字幕、预览、报告可以被反复生成，但模型文件本身是高价值资产，必须被明确登记，而不是让脚本临时猜路径。

## 1. 模型资产和普通视频产物不同

模型资产具有以下特点：

- 体积大
- 来源复杂
- 训练成本高
- 很容易“有文件，但没人知道哪个才是对的”
- 一旦路径漂移，就会导致评测和回归不可信

因此模型必须单独登记。

## 2. 模型必须登记到 `configs/yolo_models.yaml`

所有 runner 级调用都应先查：

- `configs/yolo_models.yaml`

而不是在代码里硬编码一堆猜测路径。

## 3. runner 只能使用已登记模型

新的 `yolo_runner` 应优先通过：

- `task_key -> model_key -> model registry`

来解析模型。

## 4. 缺失模型不能伪造结果

如果模型文件不存在：

- 不生成假结果
- 不伪造成功报告
- run 状态必须是 `failed`
- 报告中必须写明 expected path 和 next action

## 5. `best.pt` 和 `last.pt` 的区别

- `best.pt`
  - 通常是训练过程中验证表现最好的 checkpoint
  - 更适合作为正式评测模型
- `last.pt`
  - 通常是训练结束时的最后 checkpoint
  - 更适合继续训练、debug 或恢复现场

正式注册时，优先考虑 `best.pt`。

## 6. pretrained 模型和 custom 模型的区别

- pretrained
  - 官方或通用预训练模型
  - 常用于 baseline
- custom
  - 自己训练或导出的模型
  - 常用于业务评测、对照实验和迭代版本

## 7. 如何注册 `player_v1`

先扫描模型资产：

```bash
python -m modules.yolo_lab.model_asset_manager scan \
  --roots delta-yolo-analysis/models delta-yolo-analysis/runs runs storage/runs \
  --out storage/runs/model_scan_latest
```

确认候选 `best.pt` 后，再执行：

```bash
python -m modules.yolo_lab.model_importer register \
  --model-key player_v1 \
  --model-path <真实 best.pt 路径>
```

## 8. 如何以后注册 `player_v2`

1. 先准备真实模型文件
2. 在 `configs/yolo_models.yaml` 中新增 `player_v2`
3. 再在 `configs/yolo_tasks.yaml` 中新增相应任务

## 9. 如何以后注册 `yolo11m`

方式相同：

1. 先确认模型文件真实存在
2. 再登记模型
3. 再登记任务

## 10. 为什么不能让脚本自己猜模型路径

因为猜路径会带来这些问题：

- 同名文件太多
- 不知道哪个是 best，哪个是 last
- 不知道模型属于哪个实验
- 不知道这次评测到底用了哪个 checkpoint
- 后续 compare 和 Web 管理无法可信追踪

因此必须：

- 先盘点模型资产
- 再登记模型
- 最后由 runner 使用登记结果
## Registration Log

- `2026-05-22T15:57:57.414411` registered `player_v1` -> `delta-yolo-analysis/runs/player/player_v1/weights/best.pt`
- sha256: `2e61bddd803bcd182024b8cadb162d54ac8e4bf933cac414643ef429f4a083cb`


- `2026-05-22T15:58:37.847054` registered `player_v1` -> `delta-yolo-analysis/runs/player/player_v1/weights/best.pt`
- sha256: `2e61bddd803bcd182024b8cadb162d54ac8e4bf933cac414643ef429f4a083cb`
