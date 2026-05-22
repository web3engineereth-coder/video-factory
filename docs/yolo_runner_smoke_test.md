# YOLO Runner Smoke Test

本文件说明如何验证 `modules.yolo_lab.yolo_runner` 已接入新的 run / artifact / report / manifest SOP。

本 smoke test 只验证 YOLO 分析产线接入，不涉及训练、TTS 或正式剪辑。

## 1. 如何运行 `yolo_runner`

```bash
python -m modules.yolo_lab.yolo_runner run \
  --project delta_yolo \
  --episode ep03 \
  --input-video delta-yolo-analysis/input/video_01.mp4 \
  --model delta-yolo-analysis/yolov8n.pt
```

## 2. 预期生成哪些目录

成功或失败都应至少生成：

```text
storage/runs/{run_id}/
```

并包含：

- `manifest.json`
- `inputs.json`
- `outputs.json`
- `log.txt`
- `artifacts/yolo/`
- `reports/`
- `work/`

## 3. 预期生成哪些文件

成功时应看到：

- `artifacts/yolo/preview_detect.mp4`
- `artifacts/yolo/detections.json`
- `artifacts/yolo/extracted_frames/`
- `artifacts/yolo/best_config.json`
- `reports/yolo_report.md`

## 4. 如何判断这次 run 成功

以下条件都满足时，可视为成功：

1. `yolo_runner` 返回 0
2. `manifest.json` 中 `status` 为 `success`
3. `inputs.json` 记录了输入视频与模型
4. `outputs.json` 记录了标准输出路径和 legacy output 路径
5. `artifacts/yolo/` 中存在标准化输出文件
6. `reports/yolo_report.md` 中写明 legacy 脚本调用和输出列表

## 5. 如果旧脚本失败，应该看哪个 log 和 report

优先看：

- `storage/runs/{run_id}/log.txt`
- `storage/runs/{run_id}/reports/yolo_report.md`

其中：

- `log.txt` 记录实际执行命令、stdout、stderr、return code
- `yolo_report.md` 记录 run 元信息、legacy 输出路径、失败原因和下一步建议
