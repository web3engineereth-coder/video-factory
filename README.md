# web3-video-factory

本项目正在进行结构治理。

当前阶段目标不是新增功能，而是统一目录、统一路径、统一运行产物位置，为后续的 YOLO 训练、TTS、自动剪辑、字幕生成、BGM 合成和 Web 化做好基础设施。

## 当前结构治理原则

- 不删除现有文件
- 不移动 `GPT-SoVITS/` 内部文件
- 不修改 `voice-lab/` 训练逻辑
- 不重写现有核心算法
- 对不确定用途的旧目录，仅标记为 legacy，暂不清理

## 新标准目录

```text
apps/
modules/
projects/
storage/
external/
configs/
docs/
```

详细约束见：

- `configs/paths.yaml`
- `docs/output_contract.md`
- `docs/refactor_report.md`
- `modules/pipeline/README.md`

## Pipeline Runtime Core

当前已经提供一组最小可执行 runtime core 工具：

- `python -m modules.pipeline.run_manager create`
  - 创建标准 run 目录与运行清单
- `python -m modules.pipeline.artifact_manager scan`
  - 扫描 legacy 输出目录并生成产物索引
- `python -m modules.pipeline.publish_guard check`
  - 检查某个 export 目录是否满足基础发布条件
- `modules.pipeline.path_resolver`
  - 统一读取 `configs/paths.yaml`，禁止业务脚本自行硬编码 `input` / `output` 路径

示例：

```bash
python -m modules.pipeline.run_manager create \
  --project delta_yolo \
  --episode ep03 \
  --workflow yolo_analysis \
  --task yolo_eval
```

```bash
python -m modules.pipeline.artifact_manager scan \
  --root delta-yolo-analysis/output \
  --out storage/runs/artifact_scan_latest
```

```bash
python -m modules.pipeline.publish_guard check \
  --export-dir storage/exports/delta_yolo/ep03
```

## GPT-SoVITS 边界

`GPT-SoVITS/` 视为 external service。

- 主项目不负责修改 `GPT-SoVITS/` 内部文件
- 主项目只通过 API 调用 GPT-SoVITS
- pipeline 不允许直接写入或修改 `GPT-SoVITS/` 内部内容

如果后续需要替换 TTS 服务，也应通过统一接口替换，而不是把业务逻辑耦合进 `GPT-SoVITS/` 目录。

## 现有流程说明

仓库内仍保留现有流程与历史目录，包括但不限于：

- `scripts/`
- `voice-lab/`
- `delta-yolo-analysis/`
- `videos/`
- `runs/`
- `inbox/`

这些目录当前仍可作为 legacy 参考来源，但后续新规范以 `storage/`、`projects/`、`modules/`、`configs/` 为准。

## 使用边界

音乐必须使用自有、授权或平台允许素材。  
不要使用未经授权的 BGM。  
不要克隆第三方声音。
