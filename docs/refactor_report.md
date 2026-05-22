# Refactor Report

## 当前项目存在的问题

当前仓库不是单一应用，而是多个工作流叠加在同一个根目录中：

- 根目录短视频生产脚本
- `voice-lab/` TTS 实验与训练工作台
- `delta-yolo-analysis/` YOLO 分析与自动剪辑实验
- `GPT-SoVITS/` 第三方运行时
- 历史视频产物、训练产物、运行缓存和输入素材

主要问题如下：

1. 路径不统一  
现有产物分散在 `videos/`、`runs/`、`output/`、`voice-lab/output/`、`delta-yolo-analysis/output/` 等多个位置。

2. 运行边界不清晰  
不同脚本对输入目录、工作目录、最终输出目录的理解不同，导致可复现性弱。

3. 产品代码与运行产物混放  
源码、训练数据、模型、临时文件、最终视频、第三方依赖同时出现在仓库核心路径。

4. 第三方运行时边界未声明  
`GPT-SoVITS/` 当前位于仓库中，但它不应被主项目 pipeline 直接修改。

5. 缺少统一 run 契约  
没有统一的 `manifest.json` 与 `log.txt` 规范，长期很难审计每次运行。

## 新目录结构说明

本次只建立规范骨架，不迁移现有逻辑。

### `apps/`

- `apps/api/`
- `apps/web/`

为后续后端和 Web 入口保留位置，当前只作为结构占位。

### `modules/`

- `modules/yolo_lab/`
- `modules/tts_lab/`
- `modules/video_editor/`
- `modules/pipeline/`

用于承接未来从历史脚本中提炼出的稳定模块。

### `projects/`

- `projects/delta_yolo/`
- `projects/digital_safety/`

用于承接项目级内容与配置，而不是把所有 episode 混在根目录。

### `storage/`

- `storage/inbox/`
- `storage/raw/`
- `storage/work/`
- `storage/runs/`
- `storage/exports/`

这是新的统一运行产物边界。

### `external/`

用于声明第三方系统与运行时边界。

当前重点是把 `GPT-SoVITS/` 明确视为 external service，而不是主项目模块。

### `configs/`

用于统一路径、环境与运行契约的配置入口。

## 哪些目录暂时保留

以下目录本次不删除、不迁移，仅作为 legacy 保留：

- `scripts/`
- `voice-lab/`
- `delta-yolo-analysis/`
- `GPT-SoVITS/`
- `videos/`
- `runs/`
- `inbox/`
- `content/`
- 旧的 `output/` / `input/` / `work/` 风格路径

原则：

- 若用途明确但暂未纳入新规范，先保留
- 若用途不明确，标记为 legacy，不做破坏性处理

## 后续迁移建议

建议分四步迁移。

### 第一步：统一路径读取

先让新脚本或薄封装只从 `configs/paths.yaml` 读标准路径，不再在业务逻辑中硬编码目录。

### 第二步：统一 run 管理

让新的 pipeline 包装层统一创建：

- run 目录
- `manifest.json`
- `log.txt`

之后再逐步让 legacy 脚本接入该包装层。

### 第三步：统一最终输出位置

将正式成片逐步收敛到：

- `storage/exports/`

中间文件逐步收敛到：

- `storage/work/`

### 第四步：模块化提取

在不重写算法的前提下，把路径处理、运行上下文、产物落盘这些横切逻辑，从 legacy 脚本中抽出到 `modules/`。

## 下一步应该迁移哪个脚本

最适合优先迁移的是：

`scripts/run.py`

原因：

1. 它处于根目录自动化入口位置  
2. 它负责组织多个步骤  
3. 它最容易先接入统一路径和 run 契约  
4. 不需要先重写 YOLO、TTS 或剪辑算法本体

迁移策略建议：

- 先不改内部算法调用
- 只给它加一个新的外层路径适配层
- 让它优先学会把输入、工作目录、最终输出和运行记录写到新规范路径

完成 `scripts/run.py` 的路径治理后，再考虑迁移：

- `scripts/pipeline.py`
- `delta-yolo-analysis/scripts/run_pipeline.py`
- 与导出、字幕、剪辑相关的根目录脚本
