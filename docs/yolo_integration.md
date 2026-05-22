# YOLO Integration

本文件记录 `delta-yolo-analysis` 旧 YOLO 能力的现状，以及接入新 SOP 的建议方式。

本次只做检查与包装，不修改旧脚本。

## 1. 当前 `delta-yolo-analysis` 里有哪些可能的 YOLO 脚本

与 YOLO 直接相关的主要脚本包括：

- `delta-yolo-analysis/scripts/analyze_video.py`
  - 预训练 YOLO 推理
  - 输出带框视频、JSON report、关键帧目录
- `delta-yolo-analysis/scripts/predict_video.py`
  - 基于 `player_v1` 权重的视频推理
  - 输出带框视频、JSON report
- `delta-yolo-analysis/scripts/predict_custom.py`
  - 自定义模型推理
  - 输出带框视频
- `delta-yolo-analysis/scripts/run_pipeline.py`
  - 旧批处理编排入口
  - 内部调用 `analyze_video.py`
- `delta-yolo-analysis/scripts/compare_models.py`
  - 对比不同模型输出
- `delta-yolo-analysis/scripts/run_compare_episode_02.py`
  - 旧对比产线
- `delta-yolo-analysis/scripts/run_compare_episode_02_v2.py`
  - 旧对比产线 v2

训练与数据集相关但本次不接入：

- `train_custom.py`
- `train_player_model.py`
- `build_dataset.py`
- `merge_datasets.py`
- `download_delta_force_player.py`
- `import_player_dataset.py`

## 2. 哪些脚本负责抽帧

- `delta-yolo-analysis/scripts/extract_frames.py`
  - 按固定帧间隔抽帧
- `delta-yolo-analysis/scripts/analyze_video.py`
  - 推理后自动保存关键帧到 `frames/`
- `delta-yolo-analysis/scripts/build_dataset.py`
  - 为训练构建数据集时抽帧

## 3. 哪些脚本负责推理

- `analyze_video.py`
  - 预训练 YOLO 推理，适合当前最小接入
- `predict_video.py`
  - `player_v1` 模型推理
- `predict_custom.py`
  - 自定义模型推理

## 4. 哪些脚本负责视频输出

- `analyze_video.py`
  - 生成带框视频
- `predict_video.py`
  - 生成带框视频
- `predict_custom.py`
  - 生成带框视频
- `edit_delta_video.py`
  - 生成剪辑视频
- `run_publish_edit.py`
  - 生成整条发布视频

## 5. 哪些脚本负责 report

- `analyze_video.py`
  - 输出 `report.json`
- `predict_video.py`
  - 输出 `*_report.json`
- `inspect_datasets.py`
  - 输出数据集检查报告
- `compare_models.py` / `run_compare_episode_02*.py`
  - 输出模型对比或实验报告
- `run_publish_edit.py`
  - 输出 `edit_report.json`

## 6. 当前旧脚本默认输出到哪里

默认主要写到：

- `delta-yolo-analysis/output/video_01/`
- `delta-yolo-analysis/output/video_02/`
- `delta-yolo-analysis/output/compare/`
- `delta-yolo-analysis/output/compare_episode_02/`
- `delta-yolo-analysis/output/` 根目录下的一些扁平文件

常见文件包括：

- `annotated.mp4`
- `report.json`
- `frames/`
- `player_video_01.mp4`
- `player_video_01_report.json`
- `final_publish.mp4`
- `subtitles.srt`
- `voiceover_script.txt`
- `edit_report.json`

## 7. 接入新 SOP 时建议优先包装哪个脚本

最优先建议包装：

- `delta-yolo-analysis/scripts/analyze_video.py`

原因：

1. 它是最纯的 YOLO 推理入口
2. 输入输出边界清晰
3. 不耦合 TTS
4. 不耦合正式剪辑
5. 已经能输出：
   - 带框视频
   - `report.json`
   - 关键帧目录

因此新的 `modules.yolo_lab.yolo_runner` 当前优先包装 `analyze_video.py`。

`predict_video.py` 可以作为下一步扩展入口，用于接入 `player_v1`。

## 8. 哪些旧输出目录暂时保留为 legacy

以下目录和文件当前暂时保留为 legacy：

- `delta-yolo-analysis/output/`
- `delta-yolo-analysis/output/video_01/`
- `delta-yolo-analysis/output/video_02/`
- `delta-yolo-analysis/output/compare/`
- `delta-yolo-analysis/output/compare_episode_02/`
- `delta-yolo-analysis/output/_publish_work/`
- `delta-yolo-analysis/output/final_publish.mp4`
- `delta-yolo-analysis/output/player_video_01.mp4`
- `delta-yolo-analysis/output/player_video_01_report.json`

本次接入不会移动、删除或改写这些目录。

## 当前接入策略

新 runner 采用以下策略：

1. 新系统先创建标准 run
2. 通过 `legacy_adapter.py` 调用旧 `analyze_video.py`
3. legacy 输出先允许写到 `storage/runs/{run_id}/work/legacy_output/`
4. 然后复制到：
   - `storage/runs/{run_id}/artifacts/yolo/preview_detect.mp4`
   - `storage/runs/{run_id}/artifacts/yolo/detections.json`
   - `storage/runs/{run_id}/artifacts/yolo/extracted_frames/`
   - `storage/runs/{run_id}/artifacts/yolo/best_config.json`
5. 在 `reports/yolo_report.md` 和 `manifest.json` 中记录 legacy output 来源

## Legacy 与 External 说明

- `delta-yolo-analysis/` 旧目录暂时作为 legacy 保留
- `voice-lab/` 暂时作为 legacy / experimental 保留，不参与正式 pipeline
- `GPT-SoVITS/` 作为 external service，只允许 API 调用，不允许主 pipeline 修改其内部文件
