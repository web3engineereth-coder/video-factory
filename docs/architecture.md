# Architecture

`web3-video-factory` 的目标不是单一视频脚本集合，而是一个可扩展的多工作流 AI 内容生产系统。

当前阶段只建立架构规范，不改动既有算法，不迁移旧文件。

## 架构定位

系统需要同时支持以下内容能力：

- 真人 face 口播视频
- TTS 口播视频
- YOLO 游戏视频识别
- 从视频中提取图片、片段、证据素材
- 用户手动提供图片、视频、音频、文档
- 自动剪辑
- 自动加字幕
- BGM 合成
- 最终发布视频
- 后续 Web 化后的后端服务化调用

## 核心概念

### Asset

资产。

指系统中的任意输入或可复用素材，包括但不限于：

- 原始视频
- 原始图片
- 原始音频
- 文档
- BGM
- 模板
- 字体
- 叠层素材
- 系统生成的字幕
- 系统生成的 TTS 音频

资产不是一次性文件，而是可被引用、追踪和归档的对象。

### Episode

一期内容。

`Episode` 是内容生产的基本业务单元，用于承载：

- 主题
- 标题
- 素材选择
- 工作流类型
- 运行记录
- 最终导出

后续 Web 端也应围绕 `Episode` 组织内容。

### Workflow

工作流。

工作流定义一类生产方式，例如：

- `face_talk`
- `tts_narration`
- `yolo_analysis`
- `material_mix`
- `digital_safety`
- `hybrid`

工作流本身不等于脚本，它是输入、步骤、产物和质检约束的集合。

### Run

一次执行。

一次 `Run` 是某个工作流在某个 `Episode` 上的一次独立运行。每次运行都必须有：

- 唯一 `run_id`
- 明确输入
- 明确产物目录
- 明确日志
- 明确报告

`Run` 是复现和审计的最小执行单元。

### Artifact

运行产物。

`Artifact` 指某次 `Run` 生成的中间或分析产物，例如：

- YOLO 检测预览
- 轨迹文件
- 抽帧结果
- 时间线草稿
- 预览视频
- 字幕中间结果
- 渲染报告

`Artifact` 属于运行过程，不直接等于发布成品。

### Export

最终发布成品。

`Export` 指通过质检后允许对外发布的交付物，例如：

- final_hardsub.mp4
- final_clean.mp4
- cover.png
- publish_note.md
- export_manifest.json

正式发布必须只认 `Export`，不能直接从临时输出目录发布。

## 分层结构

### 1. Project Layer

项目层，例如：

- `projects/delta_yolo/`
- `projects/digital_safety/`

项目层负责主题边界、配置边界和 episode 组织。

### 2. Episode Layer

每个项目下有多个 `Episode`。

`Episode` 负责描述该期内容的：

- 元数据
- 资产选择
- 工作流选择
- 运行历史
- 发布结果

### 3. Workflow Layer

工作流层定义不同生产路径。

同一个 `Episode` 可以根据内容形态选择不同工作流，后续也可以有混合工作流。

### 4. Run Layer

运行层负责：

- 创建 `run_id`
- 固定输入
- 记录日志
- 记录报告
- 沉淀产物

所有自动化能力都应通过 `Run` 落盘和留痕。

### 5. Export Layer

发布层负责最终产物收口：

- 只允许从 `storage/exports/` 发布
- 必须带 `export_manifest.json`
- 必须和 `Episode`、`Run` 建立可追溯关系

## 目录责任

### `storage/library/`

资产库。

管理：

- raw 原始素材
- reusable 可复用素材
- generated 系统生成素材

### `storage/runs/`

运行层资产库。

管理：

- 每次执行的中间产物
- 日志
- 报告
- 运行清单

### `storage/work/`

工作目录。

用于需要跨步骤共享、但又不属于最终发布的中间空间。

### `storage/exports/`

最终发布成品目录。

正式发布只能从这里取文件。

## Legacy 与 External 约束

### `delta-yolo-analysis/`

当前旧目录暂时作为 legacy 保留。

- 不删除
- 不迁移
- 不直接纳入本次正式 pipeline

后续仅做逐步接入。

### `voice-lab/`

当前作为 legacy / experimental 保留。

- 不修改训练逻辑
- 暂不纳入正式 pipeline
- 后续只考虑以接口方式接入

### `GPT-SoVITS/`

作为 external service。

约束：

- 主项目只允许通过 API 调用
- 不允许主 pipeline 修改其内部文件
- 不允许把业务逻辑直接耦合进 `GPT-SoVITS/` 目录

## 面向 Web 化的要求

后续做成 Web 端后端应用时，核心实体建议保持不变：

- Asset
- Episode
- Workflow
- Run
- Artifact
- Export

这样未来只是把 CLI/脚本调度改成服务调用，而不是重新定义业务模型。
