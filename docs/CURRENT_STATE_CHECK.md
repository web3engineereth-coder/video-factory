# Current State Check

> 检查时间：2026-05-22T19:09 UTC+8  
> 执行者：workflow_planner / external_service_guard / asset_registry / 手工 inspect  
> 结论：**工作流底座稳定，可进入第 11 步**

---

## 1. 当前处于第几阶段

**第 10 步：Workflow Core v2 / 工作流校验与规划层**

validate + plan 已落地并通过验证。YOLO 产线完全闭环。TTS 框架完整，仅因 GPT-SoVITS external service 未启动而正常阻塞。

---

## 2. 已完成阶段列表

| 步骤 | 名称 | 状态 |
|---|---|---|
| 第 1 步 | 项目架构规范 / SOP / 输出契约 | ✅ 完成 |
| 第 2 步 | Runtime Core：run / manifest / log / artifact | ✅ 完成 |
| 第 3 步 | YOLO runner 接入 run 机制 | ✅ 完成 |
| 第 4 步 | YOLO model registry / task registry | ✅ 完成 |
| 第 5 步 | 模型资产扫描，修正 player_v1 路径 | ✅ 完成 |
| 第 6 步 | compare_runner：YOLO 对比，竖屏上下对比 | ✅ 完成 |
| 第 7 步 | workflow_runner：run / inspect / reuse / resume | ✅ 完成 |
| 第 8 步 | asset_promoter：workflow 产物入库 assets.yaml | ✅ 完成 |
| 第 9 步 | TTS workflow 框架 + external service guard | 🔶 框架完成，GPT-SoVITS 未启动 |
| 第 10 步 | Workflow Core v2：validate / plan | ✅ 完成（本次验证） |

---

## 3. 当前可用能力

| 能力 | 命令 | 状态 |
|---|---|---|
| 检查 workflow 前置条件 | `workflow_planner validate` | ✅ 可用 |
| 查看执行计划（不运行） | `workflow_planner plan` | ✅ 可用 |
| 执行 workflow | `workflow_runner run` | ✅ 可用 |
| 从失败步骤继续 | `workflow_runner resume` | ✅ 可用 |
| 复用已有 run | `workflow_runner run --reuse-existing` | ✅ 可用 |
| 检查 workflow run 状态 | `workflow_inspector inspect` | ✅ 可用 |
| 把产物入库 assets.yaml | `asset_promoter promote` | ✅ 可用 |
| 查看 episode 资产 | `asset_registry list` | ✅ 可用 |
| 检查外部服务 | `external_service_guard check` | ✅ 可用 |
| TTS preflight | `tts_preflight check` | ✅ 可用 |
| TTS 生成口播 | `tts_runner run` | 🔶 框架可用，GPT-SoVITS 未启动 |

---

## 4. 当前阻塞点

**唯一阻塞：GPT-SoVITS external service 未启动**

```
host: 127.0.0.1
port: 9880
reachable: false
failure_reason: ConnectionRefusedError(61, 'Connection refused')
suggested_action: Start the external GPT-SoVITS API service on 127.0.0.1:9880, then rerun.
```

系统行为符合预期：validate 失败、tts_runner 拒绝执行、assets.yaml 未写入假资产。

**无其他阻塞。**

---

## 5. ep03 当前资产表

来源：`projects/delta_yolo/episodes/ep03/assets.yaml`

| key | type | status | 路径存在 |
|---|---|---|---|
| `yolo_compare_video` | edit_preview | ready | ✅ `vertical_stack_compare.mp4` 存在 |
| `yolo_compare_summary` | report | ready | ✅ `compare_summary.md` 存在 |
| `yolo_evidence_frames` | extracted_frame | ready | ✅ 目录存在，含 frame 文件 |
| `voiceover_audio` | — | **未登记** | ✅ 正确（GPT-SoVITS 未启动） |
| `voiceover_script` | — | **未登记** | ✅ 正确 |
| `tts_manifest` | — | **未登记** | ✅ 正确 |

入库路径：
```
storage/library/generated/clips/yolo/delta_yolo/ep03/
  20260522_170924_delta_yolo_ep03_workflow_delta_yolo_compare/
    ├── vertical_stack_compare.mp4   ✅
    ├── compare_summary.md           ✅
    ├── selected_evidence_frames/    ✅（含 frame_000001_* 系列文件）
    ├── asset_manifest.json          ✅
    └── workflow_report.md           ✅
```

---

## 6. delta_yolo_compare validate / plan 结果

### validate

```
overall: pass
blockers: []
```

10 项检查全部通过：
- ✅ episode_config
- ✅ assets_config
- ✅ workflow_config
- ✅ workflow_key_match
- ✅ step.pretrained_coco_eval.model（`pretrained_yolov8n_coco` 存在）
- ✅ step.pretrained_coco_eval.input_video（`video_01.mp4` 存在）
- ✅ step.player_v1_eval.model（`player_v1` 存在）
- ✅ step.player_v1_eval.input_video
- ✅ step.compare_vertical.left_step
- ✅ step.compare_vertical.right_step

报告：`storage/runs/workflow_validate_latest/workflow_validate_report.md`

### plan

```
can_run: true
summary: total=3 / run_fresh=0 / reuse=3
```

| step | action | reuse_run_id |
|---|---|---|
| pretrained_coco_eval | ♻️ reuse | `20260522_171900_delta_yolo_ep03_pretrained_coco_eval` |
| player_v1_eval | ♻️ reuse | `20260522_171908_delta_yolo_ep03_player_v1_eval` |
| compare_vertical | ♻️ reuse | `20260522_172026_...compare_pretrained_coco_eval_vs_player_v1_eval` |

**结论：YOLO 产线全程 reuse，无需重新执行任何计算。**

报告：`storage/runs/workflow_plan_latest/workflow_plan_report.md`

---

## 7. delta_yolo_tts validate 结果

```
overall: fail
exit_code: 1
```

| check | status | detail |
|---|---|---|
| episode_config | ✅ pass | 存在 |
| assets_config | ✅ pass | 存在 |
| workflow_config | ✅ pass | `delta_yolo_tts.yaml` 存在 |
| workflow_key_match | ✅ pass | `delta_yolo_tts` |
| step.generate_voiceover.script | ✅ pass | `script.md` 存在且非空 |
| step.generate_voiceover.forbidden_keywords | ✅ pass | 无违禁词 |
| step.generate_voiceover.gpt_sovits | ❌ **fail** | `ConnectionRefusedError(61, 'Connection refused')` |

**blocker 精确定位**：`127.0.0.1:9880` 连接拒绝。

验证通过项：
- voiceover.wav **未生成**（正确）
- assets.yaml 中 `voiceover_audio` **未写入**（正确）
- `storage/library/generated/tts/` 目录**存在但为空**（无任何音频文件，正确）

---

## 8. GPT-SoVITS 服务状态

```json
{
  "service_key": "gpt_sovits",
  "api_base_url": "http://127.0.0.1:9880",
  "host": "127.0.0.1",
  "port": 9880,
  "reachable": false,
  "failure_reason": "ConnectionRefusedError(61, 'Connection refused')",
  "suggested_next_action": "Start the external GPT-SoVITS API service on 127.0.0.1:9880, then rerun the guard."
}
```

服务未运行。报告已写入：`storage/runs/service_check_latest/service_check_report.md`

---

## 9. 污染资产检查

| 检查范围 | 结果 |
|---|---|
| `ep03/assets.yaml` 含 mock/test/demo/rejected 关键词 | ✅ 无污染 |
| `storage/library/generated/` 含上述关键词的音视频文件 | ✅ 无污染 |
| `storage/library/generated/tts/` 下存在音频文件 | ✅ 无（目录为空） |

**资产库干净，无任何假音频混入。**

---

## 10. Workflow Run Inspect

### Run1：`20260522_170924_delta_yolo_ep03_workflow_delta_yolo_compare`

| 文件 | 状态 |
|---|---|
| `manifest.json` | ✅ status=success, failure_reason=null |
| `outputs.json` | ✅ 登记 vertical_stack_compare / compare_summary / selected_evidence_frames |
| `workflow_report.md` | ✅ 存在 |
| `child_runs.json` | ✅ 存在 |
| `workflow_state.json` | ✅ 存在 |
| `vertical_stack_compare.mp4`（child run） | ✅ 存在 |

### Run2：`20260522_172121_delta_yolo_ep03_workflow_delta_yolo_compare`

| 文件 | 状态 |
|---|---|
| `manifest.json` | ✅ status=success, failure_reason=null |
| `outputs.json` | ✅ 登记完整，含 baseline_preview / player_v1_preview / vertical_stack_compare 等 |
| `workflow_report.md` | ✅ 存在 |
| `child_runs.json` | ✅ 存在 |
| `workflow_state.json` | ✅ 存在 |
| `vertical_stack_compare.mp4`（child run） | ✅ 存在 |

**两次 workflow run 均完整，结构符合契约。**

---

## 11. 上下文文件检查

| 文件 | 状态 |
|---|---|
| `docs/HANDOFF_CURRENT.md` | ✅ 存在 |
| `.cursor/rules/inlook-video-factory.mdc` | ✅ 存在（alwaysApply: true） |
| `docs/tts_workflow.md` | ✅ 存在 |
| `docs/gpt_sovits_service_check.md` | ✅ 存在 |
| `docs/workflow_core_v2.md` | ⚠️ 不存在（功能在 `workflow_planner.py` 已实现，但无独立文档） |

---

## 12. 下一步建议

**结论：工作流底座检查全部通过。**

> **A. 进入第 11 步：subtitle workflow contract**

理由：
- YOLO 产线完全闭环，资产库干净，无污染
- validate / plan / run / inspect / promote 五步生命周期完整可用
- TTS 阻塞仅因外部服务未启动，pipeline 代码无缺陷
- episode assets.yaml 作为唯一资产入口已验证稳定
- 两次 workflow run 结构完整，运行记录可追溯

等待 GPT-SoVITS 启动后，TTS 只需重跑 `tts_runner run`，不需改代码。  
在等待期间可以并行推进 subtitle workflow contract 设计。

---

*报告由 Current State Check 流程生成，不包含任何代码修改。*
