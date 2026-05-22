# Pipeline Module

本目录用于沉淀 pipeline 级公共能力，而不是放具体业务算法。

当前阶段提供最小 runtime core：

- `path_resolver.py`
  - 读取 `configs/paths.yaml`
  - 统一从项目根目录解析路径
- `run_manager.py`
  - 创建标准 run 目录
  - 初始化 `manifest.json` / `log.txt` / `inputs.json` / `outputs.json`
- `artifact_manager.py`
  - 扫描 legacy 输出目录
  - 生成 `artifact_index.json` / `.csv` / `.md`
- `publish_guard.py`
  - 对 `storage/exports/...` 做基础发布检查

约束：

- 不在这里实现 YOLO、TTS、剪辑、字幕或 BGM 业务逻辑
- 不直接修改 legacy 算法脚本
- 先作为新旧脚本之间的运行治理层

当前文件：

- `__init__.py`
- `path_resolver.py`
- `run_manager.py`
- `artifact_manager.py`
- `publish_guard.py`
- `run_contract.py`

## 常用命令

创建 run：

```bash
python -m modules.pipeline.run_manager create \
  --project delta_yolo \
  --episode ep03 \
  --workflow yolo_analysis \
  --task yolo_eval
```

扫描 legacy output：

```bash
python -m modules.pipeline.artifact_manager scan \
  --root delta-yolo-analysis/output \
  --out storage/runs/artifact_scan_latest
```

检查 export：

```bash
python -m modules.pipeline.publish_guard check \
  --export-dir storage/exports/delta_yolo/ep03
```

后续 legacy 脚本迁移时，应优先复用这里的基础函数，再逐步推进路径统一和产物统一。
