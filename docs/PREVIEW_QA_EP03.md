# Preview QA Report — ep03

> 检查时间：2026-05-22 19:48 UTC+8  
> 步骤：第 15 步 Preview QA  
> 检查员：自动化 QA shell + ffprobe

---

## QA 结论

**✅ PASS — 预览版视频可用，适合今晚作为临时预览版使用。**

无 TTS、无字幕、无 final 污染。视频文件完整可播放，分辨率符合目标规格。

---

## 文件信息

| 项目 | 值 |
|---|---|
| 文件路径 | `storage/exports/delta_yolo/ep03/final_compare_preview.mp4` |
| 文件大小 | 42 MB（44,529,860 字节） |
| 容器格式 | MP4 (`mov,mp4,m4a,3gp,3g2,mj2`) |
| 视频编码 | `mpeg4` |
| 分辨率 | **1080 × 1920**（竖屏，符合抖音/短视频规格） |
| 帧率 | 24 fps |
| 时长 | **138.29 秒（约 2 分 18 秒）** |
| 是否可播放 | ✅ 是（ffprobe 成功读取，无损坏） |
| 音频流 | ❌ 无音频流（原始 YOLO 对比视频无音轨，属正常现象） |

---

## 来源追踪

| 项目 | 值 |
|---|---|
| 源资产 | `edit_preview`（优先级高于 yolo_compare_video） |
| edit_run_id | `20260522_194355_delta_yolo_ep03_edit_preview_no_tts` |
| publish_run_id | `20260522_194404_delta_yolo_ep03_publish_export_preview` |
| 渲染方式 | `copy_or_ffmpeg`（源文件已是 1080x1920，执行 direct copy） |
| 库路径 | `storage/library/generated/clips/edit/delta_yolo/ep03/.../edit_preview.mp4` |

---

## 污染检查

| 检查项 | 结果 |
|---|---|
| `final_hardsub.mp4` 存在 | ✅ 不存在（count=0） |
| fake `voiceover.wav` 存在 | ✅ 不存在（count=0） |
| fake `subtitles.srt` 存在 | ✅ 不存在（count=0） |
| fake `subtitles.ass` 存在 | ✅ 不存在（count=0） |
| `assets.yaml` 含 `edit_preview` | ✅ 存在（status: selected） |
| `assets.yaml` 含 `final_draft_video` | ✅ 不存在（clean） |
| `assets.yaml` 含 `final_hardsub_video` | ✅ 不存在（clean） |
| `export_preview_manifest.json` 存在 | ✅ 存在，`exported: true` |
| `publish_report.md` 标记 preview only | ✅ 明确写明 `not_final_reason: no TTS / no subtitles / preview only` |

---

## `export_preview_manifest.json` 摘要

```json
{
  "mode": "export_preview",
  "source_asset": "edit_preview",
  "output": "storage/exports/delta_yolo/ep03/final_compare_preview.mp4",
  "exported": true,
  "not_final_reason": "no TTS / no subtitles / preview only"
}
```

---

## 音频说明

原始 `yolo_compare_video` 在 YOLO compare run 时已无音频轨（compare pipeline 生成的对比视频仅包含画面）。

当前 `final_compare_preview.mp4` 无音频属**预期行为**，不影响今晚预览用途：

- 预览用途：验证画面内容、检测框可见性、视频结构
- 音频将在 TTS 就绪（GPT-SoVITS 启动）后通过 `final_with_voice` edit run 合入

---

## 当前 ep03 资产状态

| 资产 | 状态 |
|---|---|
| `yolo_compare_video` | ✅ ready |
| `yolo_compare_summary` | ✅ ready |
| `yolo_evidence_frames` | ✅ ready |
| `edit_preview` | ✅ selected（本步生成） |
| `voiceover_audio` | 🔶 blocked（GPT-SoVITS 未启动） |
| `voiceover_script` | 🔶 blocked |
| `subtitle_srt` / `subtitle_ass` | 🔶 blocked |
| `final_draft_video` | 🔶 blocked |

---

## 是否建议今晚使用此预览版

**✅ 建议使用。**

- 画面完整，1080×1920，2 分 18 秒
- 内容：YOLO 对比视频（baseline vs player_v1），检测框可见
- 无 TTS 口播，无字幕，纯画面预览
- 适合用于：内容结构 review、剪辑节奏验证、内部确认
- **不适合**：对外发布、正式抖音上传（缺口播和字幕）

---

## 下一步建议

**最短路径（进入第 16 步）：**

| 优先级 | 任务 | 前置条件 |
|---|---|---|
| P1 | 启动 GPT-SoVITS 服务 | 本地或远程 API 可达 |
| P2 | 运行 `delta_yolo_tts` workflow | GPT-SoVITS 就绪 |
| P3 | `voiceover_audio` promote → `assets.yaml` | TTS run 成功 |
| P4 | 运行 `delta_yolo_subtitle` workflow | voiceover_audio + voiceover_script 就绪 |
| P5 | 运行 `delta_yolo_edit_final` workflow | voiceover_audio + subtitle_ass 就绪 |
| P6 | 运行 `delta_yolo_export_final` workflow | final_draft_video + publish_note 就绪 |

当 P1-P2 完成后，P3-P6 可以顺序执行，每步通过 `workflow_planner validate` 确认就绪后再 `run`。
