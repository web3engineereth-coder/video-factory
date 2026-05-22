# Milestone: ep03 Workflow Runtime Ready

> 冻结时间：2026-05-22  
> 里程碑编号：Step 16 — Workflow Milestone Freeze  
> 状态：**✅ 里程碑达成，代码可提交**

---

## 1. 当前已完成步骤

| 步骤 | 内容 | 状态 |
|---|---|---|
| Step 1–9 | Runtime core / YOLO runner / model registry / compare runner / workflow_runner / asset_promoter | ✅ 完成 |
| Step 10 | Workflow Core v2：validate / plan 命令 | ✅ 完成 |
| Step 11 | Subtitle Workflow Contract（subtitle_lab + workflow contract，blocked 正确） | ✅ 完成 |
| Step 12 | Edit Workflow Contract（edit_lab + workflow contract，preview ready / final blocked） | ✅ 完成 |
| Step 13 | Publish/Export Workflow Contract（publish_lab + workflow contract，preview ready / final blocked） | ✅ 完成 |
| Step 14 | 实际 no_tts preview render + export（真实视频生成） | ✅ 完成 |
| Step 15 | Preview QA（ffprobe 质检，全部通过） | ✅ 完成 |
| Step 16 | Workflow Milestone Freeze（里程碑文档冻结） | ✅ 本步骤 |

---

## 2. 已完成的工作流能力

### 2.1 workflow catalog（7 个工作流，全部进入 validate/plan 体系）

```
uv run python -m modules.pipeline.workflow_catalog list \
  --project delta_yolo --episode ep03
```

| workflow_key | 状态 | 说明 |
|---|---|---|
| `delta_yolo_compare` | ✅ ready | YOLO 模型对比，已跑通 |
| `delta_yolo_tts` | 🔶 blocked_external_service | GPT-SoVITS 未启动 |
| `delta_yolo_subtitle` | 🔶 blocked_missing_assets | 缺 voiceover_audio / voiceover_script |
| `delta_yolo_edit_preview` | ✅ ready | no_tts 预览剪辑，已跑通 |
| `delta_yolo_edit_final` | 🔶 blocked_missing_assets | 缺 voiceover_audio / subtitle_ass |
| `delta_yolo_export_preview` | ✅ ready | 预览导出，已跑通 |
| `delta_yolo_export_final` | 🔶 blocked_missing_assets | 缺 final_draft_video / publish_note |

### 2.2 已实现的 pipeline 模块

| 模块 | 路径 | 能力 |
|---|---|---|
| `workflow_runner` | `modules/pipeline/workflow_runner.py` | run / resume / reuse-existing |
| `workflow_planner` | `modules/pipeline/workflow_planner.py` | validate / plan |
| `workflow_catalog` | `modules/pipeline/workflow_catalog.py` | list 全部 workflow 状态 |
| `workflow_step_adapter` | `modules/pipeline/workflow_step_adapter.py` | SubtitleTaskAdapter / EditTaskAdapter / PublishTaskAdapter |
| `asset_promoter` | `modules/pipeline/asset_promoter.py` | promote run 产物到 assets.yaml |
| `asset_registry` | `modules/pipeline/asset_registry.py` | load / save / list episode 资产 |
| `external_service_guard` | `modules/pipeline/external_service_guard.py` | TCP/HTTP 服务可达性检查 |
| `run_manager` | `modules/pipeline/run_manager.py` | 创建标准 run 目录 |
| `edit_lab` | `modules/edit_lab/` | edit_runner / edit_config / edit_checker |
| `subtitle_lab` | `modules/subtitle_lab/` | subtitle_runner / subtitle_config / subtitle_checker |
| `publish_lab` | `modules/publish_lab/` | publish_runner / publish_config / publish_checker |
| `tts_lab` | `modules/tts_lab/` | tts_runner / tts_preflight / gpt_sovits_adapter（阻塞在服务端） |
| `yolo_lab` | `modules/yolo_lab/` | yolo_runner / compare_runner / model_registry / task_registry |

---

## 3. 当前 ep03 已有资产

文件：`projects/delta_yolo/episodes/ep03/assets.yaml`

| key | type | status | 说明 |
|---|---|---|---|
| `yolo_compare_video` | edit_preview | ✅ ready | YOLO 对比竖屏视频（1080x1920，138s，无音频） |
| `yolo_compare_summary` | report | ✅ ready | 对比摘要报告 |
| `yolo_evidence_frames` | extracted_frame | ✅ ready | 差异证据帧目录 |
| `edit_preview` | edit_preview | ✅ selected | no_tts 预览版剪辑（来自 Step 14） |

---

## 4. Preview 视频路径

```
storage/exports/delta_yolo/ep03/final_compare_preview.mp4
```

**不要把此文件当正式发布版。** 这是内部预览用途，无口播，无字幕。

---

## 5. Preview 视频 QA 结果

> 详见 `docs/PREVIEW_QA_EP03.md`

| 项目 | 结果 |
|---|---|
| 文件存在 | ✅ |
| 文件大小 | 42 MB（44,529,860 字节） |
| 容器格式 | MP4 |
| 分辨率 | **1080 × 1920** |
| 帧率 | 24 fps |
| 时长 | **138.29 秒（约 2 分 18 秒）** |
| 可播放 | ✅ ffprobe 正常读取，无损坏 |
| 音频 | ❌ 无音频（原始对比视频无音轨，预期行为） |
| 污染检查 | ✅ 无 final_hardsub / fake TTS / fake subtitle |
| QA 结论 | ✅ **PASS** |

---

## 6. 当前阻塞项

### 6.1 GPT-SoVITS 未启动

- 服务地址：`127.0.0.1:9880`
- 错误：`ConnectionRefusedError(61, 'Connection refused')`
- 影响：`delta_yolo_tts` workflow blocked，voiceover_audio 无法生成

### 6.2 voiceover_audio 缺失

- 原因：依赖 GPT-SoVITS
- 影响：`delta_yolo_subtitle` / `delta_yolo_edit_final` 均 blocked

### 6.3 subtitle_ass / subtitle_srt 缺失

- 原因：依赖 voiceover_audio 和 voiceover_script
- 影响：`delta_yolo_edit_final` blocked

### 6.4 final_draft_video 缺失

- 原因：依赖 voiceover_audio + subtitle_ass + edit 渲染引擎
- 影响：`delta_yolo_export_final` blocked

### 6.5 final_hardsub.mp4 未生成

- 原因：依赖 final_draft_video，而 final_draft_video 尚未生成
- 当前 `storage/exports/delta_yolo/ep03/` 中只有 `final_compare_preview.mp4`

---

## 7. 当前禁止事项

1. **不要把 `final_compare_preview.mp4` 当正式发布版上传抖音**
   - 无口播，无字幕，纯画面，内容不完整
2. **不要伪造 TTS**
   - 禁止生成任何假的 `voiceover.wav` / `tts.wav`
   - 只有 GPT-SoVITS 产出的口播才允许进入 pipeline
3. **不要伪造字幕**
   - 禁止生成任何假的 `.srt` / `.ass` 文件
   - 只有基于真实 voiceover_audio 对齐的字幕才允许进入 pipeline
4. **不要生成 `final_hardsub.mp4`**
   - 在 `delta_yolo_edit_final` validate 通过之前，不运行 final_with_voice render
5. **不要直接读取 `storage/runs/` 路径给下游使用**
   - 必须通过 `assets.yaml` → asset_promoter 流程
6. **不要修改 `voice-lab/` 或 `GPT-SoVITS/` 内部文件**
7. **不要让 mock/test/demo/rejected 文件进入 assets.yaml 或 storage/exports**

---

## 8. 下一阶段路线

### 路线 A：完善正式链路（推荐）

```
启动 GPT-SoVITS 服务（127.0.0.1:9880）
  ↓
workflow_planner validate --workflow delta_yolo_tts   # 确认服务就绪
  ↓
tts_runner run --project delta_yolo --episode ep03   # 生成 voiceover.wav
  ↓
asset_promoter promote --workflow delta_yolo_tts      # voiceover_audio 入库
  ↓
workflow_planner validate --workflow delta_yolo_subtitle  # 检查字幕前置
  ↓
subtitle_runner run --project delta_yolo --episode ep03  # 生成 .srt / .ass
  ↓
workflow_planner validate --workflow delta_yolo_edit_final  # 检查 final edit 前置
  ↓
edit_runner run --mode final_with_voice               # 生成 final_draft.mp4
  ↓
publish_runner run --mode export_final                # 生成 final_hardsub.mp4
```

**每步执行前都要先 validate，通过后再 run。**

### 路线 B：今晚只做内容 review（轻量）

1. 本地播放 `storage/exports/delta_yolo/ep03/final_compare_preview.mp4`
2. 人工筛选 30–40 秒内容高光片段
3. 记录片段时间点（写入 `ep03/script.md` 或 `ep03/shot_plan.md`）
4. 等 GPT-SoVITS 就绪后再跑正式 TTS → 字幕 → final edit

路线 B 不需要运行任何代码，不会产生任何污染。

---

## 9. Git 提交建议

```
feat: stabilize ep03 workflow runtime and no-tts preview export
```

**建议提交的文件范围：**

```
modules/pipeline/workflow_runner.py
modules/pipeline/workflow_planner.py
modules/pipeline/workflow_catalog.py
modules/pipeline/workflow_step_adapter.py
modules/subtitle_lab/
modules/edit_lab/
modules/publish_lab/
configs/subtitle_pipeline.yaml
configs/edit_pipeline.yaml
configs/publish_pipeline.yaml
configs/workflows/delta_yolo_subtitle.yaml
configs/workflows/delta_yolo_edit_preview.yaml
configs/workflows/delta_yolo_edit_final.yaml
configs/workflows/delta_yolo_export_preview.yaml
configs/workflows/delta_yolo_export_final.yaml
projects/delta_yolo/episodes/ep03/assets.yaml
projects/delta_yolo/episodes/ep03/workflow_subtitle.yaml
projects/delta_yolo/episodes/ep03/workflow_edit.yaml
projects/delta_yolo/episodes/ep03/workflow_publish.yaml
docs/HANDOFF_CURRENT.md
docs/CURRENT_STATE_CHECK.md
docs/PREVIEW_QA_EP03.md
docs/MILESTONE_EP03_WORKFLOW_READY.md
docs/edit_workflow.md
docs/subtitle_workflow.md
docs/publish_workflow.md
.cursor/rules/inlook-video-factory.mdc
```

**不建议提交：**

```
storage/runs/          # 运行时临时记录，不入库
storage/exports/       # 输出产物，不入 git
storage/library/       # 生成资产，不入 git
```

---

## 10. 里程碑摘要

> 这是 web3-video-factory 项目的第一个完整 workflow runtime 里程碑。

从无到有，建立了：
- 7 个 workflow 合同（compare / tts / subtitle / edit_preview / edit_final / export_preview / export_final）
- 完整的 validate → plan → run → inspect → promote 生命周期
- 3 条 ready 路径（compare / edit_preview / export_preview）
- 4 条 blocked 路径（正确阻塞，原因明确）
- 1 个可用的内部预览视频（1080x1920，138s，无口播，无字幕）

**下一个里程碑**：GPT-SoVITS 服务启动后，跑通 TTS → 字幕 → final edit → final export 完整链路，产出第一个可对外发布的正式 ep03 视频。
