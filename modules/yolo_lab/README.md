# YOLO Lab

`modules/yolo_lab/` 用于把 legacy 的 `delta-yolo-analysis` YOLO 推理能力接入新的 run / artifact / report / manifest SOP。

当前阶段只接入：

- `delta_yolo` 项目的 YOLO 分析产线

当前不接入：

- TTS
- 正式剪辑
- 训练
- `voice-lab/`
- `GPT-SoVITS/`

## 文件说明

- `yolo_config.py`
  - 读取 `configs/yolo_pipeline.yaml`
- `legacy_adapter.py`
  - 调用 legacy YOLO 脚本
  - 不改旧算法
- `yolo_runner.py`
  - 创建标准 run
  - 记录 inputs / outputs / manifest / report
  - 将旧输出收口到 `storage/runs/{run_id}/artifacts/yolo/`

## 运行命令

```bash
python -m modules.yolo_lab.yolo_runner run \
  --project delta_yolo \
  --episode ep03 \
  --input-video delta-yolo-analysis/input/video_01.mp4 \
  --model delta-yolo-analysis/yolov8n.pt
```

## 运行结果

成功时会创建：

```text
storage/runs/{run_id}/
```

并生成：

- `artifacts/yolo/preview_detect.mp4`
- `artifacts/yolo/detections.json`
- `artifacts/yolo/extracted_frames/`
- `artifacts/yolo/best_config.json`
- `reports/yolo_report.md`

如果 legacy 脚本仍写入原目录，也会：

- 将结果复制到标准目录
- 在报告和 `manifest.json` 中记录 `legacy_output_path`
