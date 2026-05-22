# Refactor Plan

本文件定义下一步如何把 legacy YOLO、TTS、剪辑脚本逐步接入新 SOP。

当前阶段仍然遵守以下约束：

- 不迁移旧文件
- 不修改旧脚本
- 不删除旧产物

## 接入总原则

1. 先包裹，再替换  
2. 先统一路径，再统一接口  
3. 先补运行记录，再补模块抽象  
4. legacy 目录保留，逐步去耦  

## 旧系统现状

### YOLO

当前主要 legacy 目录：

- `delta-yolo-analysis/`

特点：

- 具备独立输入、输出、数据集、模型、脚本
- 暂不按新 `Run` 契约输出

### TTS

当前主要 legacy 目录：

- `voice-lab/`
- `GPT-SoVITS/`

特点：

- `voice-lab/` 负责实验和训练
- `GPT-SoVITS/` 是 external service
- 正式 pipeline 暂不直接接入训练逻辑

### 剪辑

当前 legacy 脚本分散在根目录 `scripts/` 与 `delta-yolo-analysis/scripts/`

特点：

- 输出路径不统一
- 中间产物与正式产物边界不统一

## 建议接入顺序

### 第一步：接入统一 Run 契约

先让新的包装层负责：

- 创建 `run_id`
- 创建 `storage/runs/{run_id}/`
- 写 `manifest.json`
- 写 `log.txt`
- 创建 `artifacts/` 与 `reports/`

这一层优先复用：

- `modules/pipeline/run_contract.py`

先不动 legacy 算法，只在调用前后做外层包装。

### 第二步：为 YOLO 建立适配层

新增一个薄适配器，负责：

- 从 `Episode` 读取配置
- 把输入视频映射到新 `storage/library/raw/videos/game/`
- 把 legacy YOLO 输出复制或登记到新 `storage/runs/{run_id}/artifacts/yolo/`

这一步不改 `delta-yolo-analysis/` 内部逻辑，只增加新出口规范。

优先接入脚本建议：

- `delta-yolo-analysis/scripts/run_pipeline.py`
- `delta-yolo-analysis/scripts/analyze_video.py`

### 第三步：为 TTS 建立适配层

TTS 只接 API 层，不接训练层。

适配层负责：

- 从 `Episode` 读取脚本
- 调用 external GPT-SoVITS API
- 把生成音频统一登记到 `storage/library/generated/tts/{project}/{episode}/{run_id}/`
- 产出 `tts_manifest.json` 和检查报告

这一步不修改：

- `voice-lab/` 训练逻辑
- `GPT-SoVITS/` 内部文件

优先接入对象建议：

- `voice-lab/scripts/run_tts.py` 的调用方式

但正式 pipeline 只通过 API 契约接入，不把 `voice-lab/` 直接纳入主链路。

### 第四步：为字幕建立适配层

新增字幕薄适配器，负责：

- 把 legacy 字幕产物归档到 `storage/library/generated/subtitles/{project}/{episode}/{run_id}/`
- 生成 `subtitle_manifest.json`

优先接入脚本建议：

- `scripts/make_subtitles.py`
- `scripts/burn_subtitles.py`

### 第五步：为自动剪辑建立适配层

新增 edit 适配器，负责：

- 统一 `timeline.json`
- 统一 draft / hardsub 预览位置
- 统一 `edit_report.md`
- 统一 `render_manifest.json`

优先接入脚本建议：

- `scripts/make_video.py`
- `scripts/assemble_video.py`
- `delta-yolo-analysis/scripts/edit_delta_video.py`

### 第六步：统一 Export 出口

所有正式发布产物最终收口到：

```text
storage/exports/{project}/{episode}/
```

在这一步之前，不强制改 legacy 中间产物路径；在这一步之后，禁止直接从 legacy 输出目录发布。

## 每类脚本的最小改造方式

### YOLO 脚本

最小改造目标：

- 保持原输入逻辑
- 保持原算法逻辑
- 外部包装新 `Run`
- 复制或登记结果到新 artifacts 路径

### TTS 脚本

最小改造目标：

- 不碰训练
- 不碰 GPT-SoVITS 内部
- 只接 API 调用
- 把结果归档到 generated/tts

### 剪辑脚本

最小改造目标：

- 不重写剪辑算法
- 统一预览文件名和路径
- 统一报告与 manifest
- 最终只从 exports 发布

## 关键里程碑

1. 先完成 `Run` 外层包装  
2. 先让新系统能“记账” legacy 产物  
3. 再逐步让 legacy 产物“落到标准目录”  
4. 最后才考虑模块化和服务化  

## 不变约束

- `delta-yolo-analysis/` 旧目录暂时作为 legacy 保留
- `voice-lab/` 暂时作为 legacy / experimental 保留，不参与正式 pipeline
- `GPT-SoVITS/` 作为 external service，只允许 API 调用，不允许主 pipeline 修改其内部文件
