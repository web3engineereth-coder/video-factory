# Runtime Core Smoke Test

本文件说明如何验证 pipeline runtime core 已经可用。

本 smoke test 只验证运行内核，不执行 YOLO、TTS、剪辑业务。

## 1. 创建 run

执行：

```bash
python -m modules.pipeline.run_manager create \
  --project delta_yolo \
  --episode ep03 \
  --workflow yolo_analysis \
  --task yolo_eval
```

通过标准：

- 输出包含 `run_id`
- `storage/runs/{run_id}/` 被创建
- 目录中存在：
  - `manifest.json`
  - `log.txt`
  - `inputs.json`
  - `outputs.json`
  - `artifacts/`
  - `reports/`
  - `work/`

## 2. 扫描旧 output

执行：

```bash
python -m modules.pipeline.artifact_manager scan \
  --root delta-yolo-analysis/output \
  --out storage/runs/artifact_scan_latest
```

通过标准：

- 生成 `storage/runs/artifact_scan_latest/`
- 其中存在：
  - `artifact_index.json`
  - `artifact_index.csv`
  - `artifact_index.md`

## 3. 查看 `artifact_index.md`

打开：

```text
storage/runs/artifact_scan_latest/artifact_index.md
```

通过标准：

- 能看到扫描根目录
- 能看到文件数量
- 能看到每个文件的 role / media_type / risk / action / reason

## 4. 执行 `publish_guard`

执行：

```bash
python -m modules.pipeline.publish_guard check \
  --export-dir storage/exports/delta_yolo/ep03
```

通过标准：

- 生成 `publish_check_report.md`
- 路径为 `storage/exports/delta_yolo/ep03/publish_check_report.md`
- 若缺少正式发布文件，应返回非 0 状态码
- 若目录完整，应返回 0 状态码

## 5. 什么结果算通过

以下情况视为 runtime core smoke test 通过：

1. `run_manager create` 能创建标准 run 目录
2. `artifact_manager scan` 能生成三份索引文件
3. `artifact_index.md` 可人工查看并理解扫描结果
4. `publish_guard check` 能生成检查报告并用退出码表达通过或失败
