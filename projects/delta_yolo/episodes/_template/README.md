# Episode Template

本目录用于定义 `delta_yolo` 项目的标准 episode 结构。

## 文件说明

- `episode.yaml`
  - 本期的基础元数据与路径声明
- `assets.yaml`
  - 本期使用的输入资产与选中资产
- `workflow.yaml`
  - 本期选择的工作流与质检要求
- `script.md`
  - 文案或旁白草稿
- `shot_plan.md`
  - 镜头与素材编排
- `publish_note.md`
  - 发布说明草稿
- `assets/`
  - 本期专属素材

## 使用原则

- 不在这里放训练数据
- 不在这里放随机临时文件
- 正式成片应输出到 `storage/exports/`
- 中间产物应输出到 `storage/runs/{run_id}/artifacts/`
- 每次运行应在 `storage/runs/` 中留档
- `delta-yolo-analysis/` 旧目录暂时作为 legacy 保留
- `voice-lab/` 暂时作为 legacy / experimental 保留，不参与正式 pipeline
- `GPT-SoVITS/` 作为 external service，只允许 API 调用，不允许主 pipeline 修改其内部文件
