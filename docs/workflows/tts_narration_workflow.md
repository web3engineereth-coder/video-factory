# TTS Narration Workflow

`tts_narration` 用于以 TTS 口播为主的内容生产。

## 适用场景

- 无真人出镜
- 需要系统生成旁白
- 以图文、录屏、证据片段和混剪为主体

## 典型输入

- 脚本
- 图片 / 视频 / 录屏素材
- BGM
- TTS 配置

## 典型输出

- voiceover
- 字幕
- 时间线草稿
- 最终成片

## 约束

- 正式 voiceover 不能使用 mock/test/demo/rejected 文件
- `voice-lab/` 暂时作为 legacy / experimental 保留，不参与正式 pipeline
- `GPT-SoVITS/` 作为 external service，只允许 API 调用，不允许主 pipeline 修改其内部文件
- `delta-yolo-analysis/` 旧目录暂时作为 legacy 保留
