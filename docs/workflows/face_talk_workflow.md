# Face Talk Workflow

`face_talk` 用于真人 face 口播视频生产。

## 适用场景

- 真人出镜讲解
- 以 face 视频作为主叙事载体
- 可混入截图、证据图、屏幕录制和补充素材

## 典型输入

- face 视频
- 补充图片
- 屏幕录制
- 文案
- BGM

## 典型输出

- 字幕
- 剪辑草稿
- 带字幕预览
- 最终发布视频

## 约束

- 正式发布仍必须走 `storage/exports/`
- `delta-yolo-analysis/` 旧目录暂时作为 legacy 保留
- `voice-lab/` 暂时作为 legacy / experimental 保留，不参与正式 pipeline
- `GPT-SoVITS/` 作为 external service，只允许 API 调用，不允许主 pipeline 修改其内部文件
