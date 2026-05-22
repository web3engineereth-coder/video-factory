# SOP

本文件定义 `web3-video-factory` 的统一内容生产 SOP。

本 SOP 当前只定义规范，不直接替换 legacy 脚本。

## SOP 总则

1. 先入库，再引用  
2. 先建 episode，再执行 workflow  
3. 每次执行都必须有 run  
4. 所有中间产物必须留痕  
5. 正式发布只能从 `storage/exports/` 出口完成  

## 标准步骤

### 1. 导入素材到 `storage/library/raw`

所有用户提供或系统采集到的原始素材，必须先进入：

- `storage/library/raw/videos/`
- `storage/library/raw/images/`
- `storage/library/raw/audio/`
- `storage/library/raw/docs/`

不允许直接拿桌面临时文件、聊天缓存文件或脚本目录文件进入正式生产流程。

### 2. 创建 episode

在目标项目中创建 `Episode`。

例如：

- `projects/delta_yolo/episodes/<episode>/`
- `projects/digital_safety/episodes/<episode>/`

### 3. 编写 `episode.yaml` / `assets.yaml` / `workflow.yaml`

每个 `Episode` 至少要定义：

- 内容元数据
- 输入资产
- 选中资产
- 工作流类型
- 输出预期
- 质检要求

### 4. 选择工作流类型

工作流类型必须显式声明。

支持类型见 `configs/workflow_types.yaml`：

- `face_talk`
- `tts_narration`
- `yolo_analysis`
- `material_mix`
- `digital_safety`
- `hybrid`

### 5. 创建 run

每次自动化执行前，必须先创建一个 `Run`。

每个 `Run` 必须有：

- `run_id`
- `manifest.json`
- `log.txt`

### 6. 生成中间产物到 `storage/runs/{run_id}/artifacts`

中间产物必须统一输出到：

```text
storage/runs/{run_id}/artifacts/
```

常见子目录例如：

- `yolo/`
- `edit/`
- `extract/`
- `analysis/`

### 7. 生成报告到 `storage/runs/{run_id}/reports`

每次执行应生成可复盘的报告，统一输出到：

```text
storage/runs/{run_id}/reports/
```

例如：

- 质检报告
- TTS 检查报告
- YOLO 配置对比报告
- 自动剪辑报告

### 8. 通过质检后输出到 `storage/exports/{project}/{episode}`

最终发布产物必须输出到：

```text
storage/exports/{project}/{episode}/
```

这里只允许放正式发布成品及其发布说明。

### 9. 禁止直接从临时 output 文件发布

明确禁止：

- 从 legacy `output/` 目录直接发布
- 从脚本目录直接发布
- 从 `storage/work/` 直接发布
- 从 `storage/runs/{run_id}/artifacts/` 直接发布

只有 `storage/exports/` 允许作为正式发布出口。

## Legacy 说明

以下目录当前仍作为 legacy 保留：

- `delta-yolo-analysis/`
- `voice-lab/`

其中：

- `delta-yolo-analysis/` 暂时作为 legacy 保留
- `voice-lab/` 暂时作为 legacy / experimental 保留，不参与正式 pipeline

## External Service 说明

`GPT-SoVITS/` 作为 external service：

- 只允许 API 调用
- 不允许主 pipeline 修改其内部文件
