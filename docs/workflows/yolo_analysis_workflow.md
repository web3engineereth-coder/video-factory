# YOLO Analysis Workflow

`yolo_analysis` 用于基于游戏或视频素材执行识别、追踪、抽帧和证据提取。

## 适用场景

- 游戏画面识别
- 检测目标出现片段
- 提取帧和证据素材
- 为后续自动剪辑提供结构化输入

## 典型输入

- game 视频
- 模型配置
- 检测阈值
- 片段提取策略

## 典型输出

- detection 预览
- track 预览
- detections.json
- tracks.json
- extracted_frames
- yolo 报告

## 约束

- `delta-yolo-analysis/` 旧目录暂时作为 legacy 保留
- 当前阶段不迁移旧 YOLO 脚本
- 后续只做逐步接入新 SOP
- `GPT-SoVITS/` 作为 external service，只允许 API 调用，不允许主 pipeline 修改其内部文件
- `voice-lab/` 暂时作为 legacy / experimental 保留，不参与正式 pipeline
