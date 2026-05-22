# Edit Workflow

`delta_yolo_edit_preview` 和 `delta_yolo_edit_final` 负责把 episode 资产组装成可发布的剪辑版本。

当前阶段：**workflow contract check only，不实际渲染视频。**

---

## 1. 两种模式

| mode | workflow | 依赖资产 | 当前状态 |
|---|---|---|---|
| `preview_no_tts` | `delta_yolo_edit_preview` | `yolo_compare_video` | ✅ 资产就绪 |
| `final_with_voice` | `delta_yolo_edit_final` | `yolo_compare_video` + `voiceover_audio` + `subtitle_ass` | 🔶 blocked |

### preview_no_tts

无口播预览剪辑。只需要 YOLO 对比视频，可以在 TTS 和字幕未就绪时提前验证剪辑结构。

用途：
- 确认视频素材可用
- 验证 timeline 设计
- 作为内部 review 草稿（不发布）

### final_with_voice

正式剪辑版本，包含：
- 口播音频（`voiceover_audio`）
- 字幕（`subtitle_ass`）
- YOLO 对比视频（`yolo_compare_video`）
- 背景音乐（BGM，来自 assets.yaml 或 reusable 库）

---

## 2. preview_no_tts 只依赖 yolo_compare_video

设计原因：

- 剪辑结构（timeline、片段顺序、时间分配）可以在 TTS 未完成时就确定
- YOLO 对比视频本身已经包含了完整的可视化内容
- 无声预览可以让内容创作者提前验证节奏和逻辑

`delta_yolo_edit_preview` validate 当前通过（`yolo_compare_video` 已在 assets.yaml）。

---

## 3. final_with_voice 依赖 voiceover_audio 和 subtitle_ass

最终版本必须包含口播和字幕，原因：

- 口播决定整体时长和节奏，timeline 必须对齐 voiceover 时间轴
- 字幕 `.ass` 直接硬嵌（hard-sub），必须在渲染时提供
- 缺少任意一个，最终 mp4 在技术上无法生成

当前 `delta_yolo_edit_final` blocked：
```
missing asset: voiceover_audio
missing asset: subtitle_ass
```

---

## 4. 为什么现在不实际渲染视频

当前 edit 模块处于 **workflow contract check** 阶段，原因：

1. 渲染引擎（FFmpeg / MoviePy pipeline）尚未接入
2. `voiceover_audio` 依赖 GPT-SoVITS，当前服务未启动
3. `subtitle_ass` 依赖 TTS 完成后的字幕生成
4. 优先保证 pipeline 完整性（validate/plan/blocked 路径正确）

contract check 的价值：
- 确认所有资产路径有效
- 确认 workflow 生命周期（validate → plan → run → inspect → promote）逻辑完整
- 为渲染引擎接入提供清晰的接口定义

---

## 5. 后续如何从 contract check 升级成真实 edit render

**第一步：TTS 成功**
```
GPT-SoVITS 启动 → tts_runner run → voiceover_audio 入库
```

**第二步：字幕生成成功**
```
subtitle_runner run → subtitles.srt + subtitles.ass → 入库
```

**第三步：delta_yolo_edit_final validate 通过**
```
uv run python -m modules.pipeline.workflow_planner validate \
  --project delta_yolo --episode ep03 --workflow delta_yolo_edit_final
```

**第四步：接入渲染引擎**

在 `edit_runner.py` 的 `run_edit()` 中，当 `status == "ready_to_render"` 时，接入实际渲染逻辑：
- 读取 `yolo_compare_video`、`voiceover_audio`、`subtitle_ass` 路径
- 调用 FFmpeg 合成 `final_draft.mp4`
- 写入 `timeline.json` 和 `edit_manifest.json`
- 状态改为 `success`

**第五步：promote**
```
uv run python -m modules.pipeline.asset_promoter promote \
  --project delta_yolo --episode ep03 \
  --workflow delta_yolo_edit_final --latest-success
```

---

## 6. 为什么 edit 不能直接读取 storage/runs

`storage/runs/` 是执行层的临时账本，其中的路径随时可能因为新 run 而失效或被覆盖。

edit workflow 如果直接从 `storage/runs/` 读取 YOLO 输出路径：
- 路径会随 run_id 变化，不稳定
- 无法判断该 run 是否已通过质检
- 无法追踪资产的 promote 状态

---

## 7. 为什么必须从 assets.yaml 读取 episode 资产

`projects/{project}/episodes/{episode}/assets.yaml` 是 episode 层的稳定资产入口：

- 只有通过 `asset_promoter promote` 的产物才会写入
- 每条资产有明确的 `status`、`source_workflow_run_id`、`path`
- 下游 workflow（edit、publish）读取 assets.yaml，而不是猜 storage/runs 路径

这样实现了资产的完整可追溯性：

```
workflow run → promote → assets.yaml → edit → promote → assets.yaml → export
```
