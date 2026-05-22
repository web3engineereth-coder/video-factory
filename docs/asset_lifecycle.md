# Asset Lifecycle

本文件定义资产从进入系统到成为正式发布物的生命周期。

## 生命周期阶段

### 1. `raw`

原始素材。

典型位置：

- `storage/library/raw/videos/`
- `storage/library/raw/images/`
- `storage/library/raw/audio/`
- `storage/library/raw/docs/`

特点：

- 不应被自动流程隐式改写
- 是追溯来源的第一现场

### 2. `reusable`

可复用素材。

典型内容：

- BGM
- 字体
- 叠层
- 模板

典型位置：

- `storage/library/reusable/`

### 3. `generated`

系统生成素材。

典型内容：

- TTS 音频
- 自动字幕
- 系统生成图片
- 系统抽取片段

典型位置：

- `storage/library/generated/`

### 4. `selected`

被某一期选中的素材。

这不是单独的物理目录，而是一种业务状态。

含义是：

- 某个 raw / reusable / generated 资产被 `Episode` 引用
- 被记录在 `assets.yaml` 或 `episode.yaml` 中

### 5. `artifact`

某次运行产物。

典型位置：

- `storage/runs/{run_id}/artifacts/`

特点：

- 属于某次 `Run`
- 可能是预览、分析、临时结果
- 不等于最终发布品

### 6. `export`

最终发布产物。

典型位置：

- `storage/exports/{project}/{episode}/`

特点：

- 必须通过质检
- 必须具备发布意义
- 必须带清单和说明

### 7. `rejected`

废弃产物。

指以下情况：

- 质检未通过
- 测试失败
- 预览不合格
- 与脚本不一致
- 不适合正式发布

`rejected` 可以保留用于排障，但禁止进入正式出口。

## 禁止规则

以下类型文件禁止进入正式发布：

- `rejected`
- `test`
- `mock`
- `demo`

这条规则适用于：

- 音频
- 字幕
- 视频
- 封面
- 报告

特别说明：

- `mock` / `test` / `demo` / `rejected` 音频禁止作为正式 voiceover 输出
- 临时测试字幕禁止进入 `storage/exports/`
- 仅供人工验收的预览文件不能冒充正式成片

## Legacy 与 External 说明

- `delta-yolo-analysis/` 旧目录暂时作为 legacy 保留
- `voice-lab/` 暂时作为 legacy / experimental 保留，不参与正式 pipeline
- `GPT-SoVITS/` 作为 external service，只允许 API 调用，不允许主 pipeline 修改其内部文件
