# Material Mix Workflow

`material_mix` 用于混合多来源素材进行内容生产。

## 适用场景

- 用户手动提供图片、视频、音频、文档
- 系统自动提取截图、证据帧、片段
- 多种资产混排生成解释型视频

## 典型输入

- raw 图片
- raw 视频
- raw 音频
- raw 文档
- generated 素材
- reusable 模板

## 典型输出

- 选中素材清单
- 剪辑草稿
- 字幕
- 发布成片

## 约束

- 资产必须先入 `storage/library/`
- 不允许绕过 `Episode` 直接发布
- `delta-yolo-analysis/` 旧目录暂时作为 legacy 保留
- `voice-lab/` 暂时作为 legacy / experimental 保留，不参与正式 pipeline
- `GPT-SoVITS/` 作为 external service，只允许 API 调用，不允许主 pipeline 修改其内部文件
