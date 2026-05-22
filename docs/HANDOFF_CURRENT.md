# HANDOFF_CURRENT — web3-video-factory

> 本文件是项目上下文交接文档。每次新会话接手前，先读此文件建立上下文，再读具体模块代码。

---

## 1. 项目定位

**web3-video-factory** 是一个多工作流 AI 内容生产系统，目标是做成 Web 端可用的后端应用。

账号背景：抖音账号 **INLOOK｜柳名**。定位：10 年 Java 后端，用 AI 重新做一遍自己。

主线内容方向：
- AI + 三角洲 + YOLO 游戏视频识别
- 内容判断优先抓评论区争议和用户想看点，不做纯技术汇报
- Web3 方向不直接币圈化，包装成"数字安全避坑"

系统支持的生产能力（按接入优先级）：
1. YOLO 游戏视频识别 ✅ 已接入
2. YOLO 模型评测与对比 ✅ 已接入
3. TTS 口播生成 🔶 框架完成，阻塞在 GPT-SoVITS 服务未启动
4. 字幕生成 ❌ 未接入
5. 自动剪辑 ❌ 未接入
6. 真人 face 口播 ❌ 未接入
7. 素材混剪 ❌ 未接入
8. 数字安全避坑内容生产 ❌ 未接入
9. Publish / Export ❌ 未接入

---

## 2. 当前目录架构

```
web3-video-factory/
├── projects/                  # 项目层（业务边界）
│   ├── delta_yolo/            # 三角洲 YOLO 项目
│   │   └── episodes/ep03/     # 当前最重要 episode
│   └── digital_safety/        # 数字安全项目（未正式启动）
│
├── configs/                   # 全局配置
│   ├── paths.yaml             # 存储路径映射
│   ├── external_services.yaml # 外部服务配置（GPT-SoVITS）
│   ├── tts_pipeline.yaml      # TTS 参数
│   ├── workflow_types.yaml
│   └── workflows/             # workflow 定义
│       ├── delta_yolo_compare.yaml
│       └── delta_yolo_tts.yaml
│
├── modules/
│   ├── pipeline/              # 核心 runtime（正式）
│   │   ├── workflow_runner.py
│   │   ├── asset_promoter.py
│   │   ├── external_service_guard.py
│   │   ├── run_manager.py
│   │   ├── artifact_manager.py
│   │   ├── publish_guard.py
│   │   └── ...
│   ├── yolo_lab/              # YOLO 能力层（正式）
│   │   ├── yolo_runner.py
│   │   ├── compare_runner.py
│   │   ├── model_registry.py
│   │   └── task_registry.py
│   └── tts_lab/               # TTS 能力层（框架完成）
│       ├── tts_runner.py
│       ├── tts_preflight.py
│       ├── gpt_sovits_adapter.py
│       └── tts_checker.py
│
├── storage/
│   ├── runs/                  # 每次执行的 run 记录
│   ├── library/generated/    # 系统生成的可复用资产
│   └── exports/               # 最终发布产物（当前未使用）
│
├── docs/                      # 设计文档
├── assets/                    # 静态资源（字体、BGM、模板）
│
├── delta-yolo-analysis/       # [LEGACY] 旧分析脚本，只读
├── voice-lab/                 # [LEGACY/EXPERIMENTAL] 训练实验，不参与正式 pipeline
└── GPT-SoVITS/                # [EXTERNAL] 只通过 API 调用，禁止修改内部
```

---

## 3. Legacy / External / Formal Pipeline 边界

| 目录 | 类型 | 允许操作 |
|---|---|---|
| `modules/pipeline/` | 正式 | 可读写，核心运行时 |
| `modules/yolo_lab/` | 正式 | 可读写，YOLO 能力层 |
| `modules/tts_lab/` | 正式 | 可读写，TTS 能力层 |
| `projects/` | 正式 | 可读写，episode 配置和资产 |
| `configs/` | 正式 | 可读写，配置文件 |
| `storage/` | 正式 | 可读写，runs / library / exports |
| `delta-yolo-analysis/` | Legacy | 只读，只能通过 wrapper/adapter 调用 |
| `voice-lab/` | Legacy/Experimental | 只读，不参与正式 pipeline |
| `GPT-SoVITS/` | External | 只能通过 API 调用（`127.0.0.1:9880`），禁止修改内部文件 |
| `scripts/` | Legacy | 旧脚本，逐步由 modules/ 接替 |

---

## 4. 当前已经完成的阶段

1. 项目架构文档建立（`docs/architecture.md` 等）
2. Runtime core 建立（Run / Artifact / Manifest 契约）
3. `artifact_manager` 扫描旧 output
4. `publish_guard` 基础检查
5. YOLO runner 接入 run 机制
6. YOLO model registry / task registry 建立
7. `player_v1` 模型路径修正
8. `pretrained_coco_eval` 已跑通
9. `player_v1_eval` 已跑通
10. `compare_runner` 已跑通，`vertical_stack_compare.mp4` 已生成
11. `workflow_runner` 已跑通 `delta_yolo_compare`
12. workflow inspect / reuse-existing / resume 已实现并验证
13. `asset_promoter` 已把 YOLO compare 产物入库到 `ep03/assets.yaml`
14. TTS workflow 框架建立（`tts_runner` / `tts_preflight` / `gpt_sovits_adapter` / `tts_checker`）
15. `external_service_guard` 和 `tts_preflight` 建立并测试

---

## 5. 当前 ep03 资产状态

文件：`projects/delta_yolo/episodes/ep03/assets.yaml`

已登记 `selected_assets`：

| key | type | status | 描述 |
|---|---|---|---|
| `yolo_compare_video` | edit_preview | ready | 对比竖屏视频 `vertical_stack_compare.mp4` |
| `yolo_compare_summary` | report | ready | 对比摘要报告 `compare_summary.md` |
| `yolo_evidence_frames` | extracted_frame | ready | 差异证据帧目录 |

source workflow run id：`20260522_170924_delta_yolo_ep03_workflow_delta_yolo_compare`

产物入库路径：
```
storage/library/generated/clips/yolo/delta_yolo/ep03/20260522_170924_.../
```

**尚未登记**（TTS 成功后自动写入）：
- `voiceover_audio`
- `voiceover_script`
- `tts_manifest`

---

## 6. 当前 TTS 阻塞原因

**直接原因：GPT-SoVITS 服务未在 `127.0.0.1:9880` 运行。**

失败链路：
1. `tts_runner` 调用 `tts_preflight`
2. `tts_preflight` 调用 `external_service_guard` 做 TCP 检查
3. `127.0.0.1:9880` 连接拒绝 → `ConnectionRefusedError(61, 'Connection refused')`
4. preflight 返回 `success=False`
5. `tts_runner` 标记 run 为 `failed`，不生成 `voiceover.wav`

**代码逻辑完全正确，不需要修改任何代码。**

---

## 7. 标准 Workflow 生命周期（5 步）

所有 workflow 的标准执行路径如下，按顺序执行：

### Step 1：validate — 检查前置条件

```bash
python -m modules.pipeline.workflow_planner validate \
  --project delta_yolo \
  --episode ep03 \
  --workflow delta_yolo_compare
```

检查内容：
- episode.yaml / assets.yaml / workflow config 是否存在
- 每个 step 的模型文件 / 输入视频 / 脚本是否存在
- tts_task：GPT-SoVITS 是否可达
- 输出：`storage/runs/workflow_validate_latest/workflow_validate_report.md`

### Step 2：plan — 查看执行计划（不运行）

```bash
python -m modules.pipeline.workflow_planner plan \
  --project delta_yolo \
  --episode ep03 \
  --workflow delta_yolo_compare
```

显示内容：
- 每个 step 是 `run_fresh` 还是 `reuse`（含 reuse run_id）
- 每个 step 的预期输入和输出
- 整体是否可以运行（`can_run: true/false`）
- 输出：`storage/runs/workflow_plan_latest/workflow_plan_report.md`

### Step 3：run — 真正执行

```bash
python -m modules.pipeline.workflow_runner run \
  --project delta_yolo \
  --episode ep03 \
  --workflow delta_yolo_compare \
  --reuse-existing
```

### Step 4：inspect — 检查运行结果

```bash
python -m modules.pipeline.workflow_inspector inspect \
  --workflow-run-id <workflow_run_id>
```

### Step 5：promote — 把产物入库

```bash
python -m modules.pipeline.asset_promoter promote \
  --project delta_yolo \
  --episode ep03 \
  --workflow delta_yolo_compare \
  --latest-success
```

---

### 当前最小动作（解除 TTS 阻塞）

第一步：先 validate 确认阻塞点
```bash
python -m modules.pipeline.workflow_planner validate \
  --project delta_yolo --episode ep03 --workflow delta_yolo_tts
```

第二步：启动 GPT-SoVITS 服务后直接跑 TTS runner
```bash
python -m modules.tts_lab.tts_runner run \
  --project delta_yolo \
  --episode ep03 \
  --script projects/delta_yolo/episodes/ep03/script.md
```

### TTS 成功后的下一步

按 `docs/refactor_plan.md` 第四步：接入字幕生成适配层，产出 `subtitles_manifest.json`，入库到 `ep03/assets.yaml`。

### 后续大方向

- 字幕生成 → 自动剪辑 → Export 收口 → Web 后端服务化

---

## 8. 禁止事项

1. **不得删除旧文件**（包括 `delta-yolo-analysis/`、`voice-lab/`、旧 `scripts/` 下的文件）
2. **不得移动旧产物**（`storage/runs/` 和 `storage/library/` 下的已有文件）
3. **不得修改 `GPT-SoVITS/` 内部文件**，只允许 API 调用
4. **不得修改 `voice-lab/` 训练逻辑**
5. **不得让 mock/test/demo/rejected 文件进入正式资产或 exports**
6. **不得在 run 失败时伪造产物**
7. **不得绕过 `projects/{project}/episodes/{episode}/assets.yaml` 直接猜 `storage/runs/` 路径**
8. **不得把 workflow 逻辑直接耦合进 `delta-yolo-analysis/` 或 `GPT-SoVITS/`**
9. **所有新能力必须走 workflow_runner + asset_promoter + assets.yaml 模式**
