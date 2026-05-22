# Publish / Export Workflow

`delta_yolo_export_preview` 和 `delta_yolo_export_final` 是 pipeline 最后一层，负责将 episode 产物输出到 `storage/exports` 供实际发布使用。

当前阶段：**workflow contract check only，不实际 export 文件。**

---

## 两种模式

| mode | workflow | 依赖资产 | 当前状态 |
|---|---|---|---|
| `export_preview` | `delta_yolo_export_preview` | `yolo_compare_video` | ✅ 可导出（contract ready） |
| `export_final` | `delta_yolo_export_final` | `final_draft_video` + `publish_note` | 🔶 blocked |

### export_preview

YOLO 对比预览导出。输出路径：

```
storage/exports/{project}/{episode}/final_compare_preview.mp4
```

用途：内部 review、内容核查，不用于正式发布。

### export_final

正式带口播字幕版本导出。输出路径：

```
storage/exports/{project}/{episode}/final_hardsub.mp4
```

要求：
- `final_draft_video`：编辑完成的正式版视频（含口播、字幕硬嵌）
- `publish_note`：发布说明文件（标题、描述、标签等）

---

## 为什么 export_final 当前 blocked

ep03 缺少以下资产：

- `final_draft_video`：依赖 TTS（`voiceover_audio`）+ 字幕（`subtitle_ass`）+ edit 渲染
- `publish_note`：需要人工撰写发布说明

blocked 原因链：

```
GPT-SoVITS 未启动
  → voiceover_audio 缺失
    → subtitle_ass 缺失
      → final_draft_video 缺失
        → export_final blocked
```

---

## export_preview 现在能通过的原因

`yolo_compare_video` 已在 `ep03/assets.yaml` 中注册（来自 Step 10 YOLO compare run）。  
export_preview 只需要这一个资产，所以 validate 通过。

---

## 为什么现在不实际 export

1. export_preview 对应的文件（`final_compare_preview.mp4`）需要 FFmpeg copy 或 remux 操作，当前渲染层未接入
2. export_final 所需的 `final_draft_video` 尚未生成
3. 当前阶段优先确保 contract 层完整，防止提前产生脏产物

contract check 的价值：
- 确认发布层的资产依赖是否满足
- 生成可追溯的 `publish_report.md` 和 `export_manifest.json`
- 为后续真实 export 提供明确的接入点

---

## 后续如何从 contract check 升级成真实 export

**export_preview 升级路径（最短）：**

1. 在 `publish_runner.py` 的 `run_publish()` 中，当 `status == "ready_to_export"` 时：
   - 创建 `storage/exports/{project}/{episode}/` 目录
   - 使用 `shutil.copy2` 或 FFmpeg remux 输出 `final_compare_preview.mp4`
   - 将 `export_manifest.json` 的 `exported` 字段改为 `true`
2. 状态改为 `success`

**export_final 升级路径（依赖链完整后）：**

```
TTS 完成 → edit 渲染完成 → publish_note 撰写
  → delta_yolo_export_final validate 通过
    → publish_runner run --mode export_final
      → final_hardsub.mp4 写入 storage/exports
```

---

## 为什么 publish 不能直接读取 storage/runs

`storage/runs/` 中的路径随每次 run 而变化。发布层如果直接读取 runs 目录：
- 路径不稳定，不同 run_id 对应不同文件
- 无法保证该 run 已通过质检和 promote 步骤
- 无法追踪资产是否已被人工确认

---

## 为什么必须从 assets.yaml 读取

`projects/{project}/episodes/{episode}/assets.yaml` 是经过 promote 的稳定资产层：
- 每条资产有 `status: ready` 标记
- 有 `source_workflow_run_id` 追溯来源
- publish 只读取 `status: ready` 的资产

完整发布链路：

```
workflow run → asset_promoter promote → assets.yaml
  → publish validate 通过 → publish run → storage/exports
```
