# Digital Safety Workflow

`digital_safety` 用于数字安全、评论解读、证据整理、录屏讲解等内容生产。

## 适用场景

- 评论截图解读
- 风险提示
- 证据链展示
- 数字安全教学

## 典型输入

- 评论截图
- 屏幕录制
- 文档
- 旁白脚本
- BGM

## 典型输出

- 素材选择结果
- 字幕
- 讲解视频
- 最终发布产物

## 约束

- 项目目录为 `projects/digital_safety/`
- 正式产物只允许写入 `storage/exports/`
- `delta-yolo-analysis/` 旧目录暂时作为 legacy 保留
- `voice-lab/` 暂时作为 legacy / experimental 保留，不参与正式 pipeline
- `GPT-SoVITS/` 作为 external service，只允许 API 调用，不允许主 pipeline 修改其内部文件
