# Subtitle Workflow

`delta_yolo_subtitle` 负责从 `voiceover_audio` 和 `voiceover_script` 生成标准字幕资产 `.srt` / `.ass`，并把结果登记为 episode 可复用资产。

## 1. 输入是什么

subtitle workflow 依赖两个已登记的 episode 资产：

| 资产 key | 类型 | 来源 |
|---|---|---|
| `voiceover_audio` | tts_audio | `delta_yolo_tts` workflow 产物 |
| `voiceover_script` | script | `tts_runner` 写入的 voiceover.txt |

这两个资产必须已经通过 `tts_runner` 生成并写入 `assets.yaml` 的 `selected_assets` 中，subtitle workflow 才能继续。

## 2. 为什么依赖 voiceover_audio 和 voiceover_script

字幕生成采用脚本对齐（script alignment）方式：

- `voiceover_script` 提供已知文本（每行对应一个口播片段）
- `voiceover_audio` 提供实际音频（用于时间轴对齐）
- 对齐算法把文本行映射到音频时间点，输出带时间码的 `.srt` / `.ass`

因此任何一个缺失，字幕都无法生成，pipeline 必须 blocked。

## 3. 为什么 TTS 没成功前 subtitle workflow 必须 blocked

时序约束：

```
TTS workflow → voiceover_audio / voiceover_script 入库 → Subtitle workflow
```

subtitle workflow 的 validate 检查会在 `assets.yaml` 里查找：

- `selected_assets` 中是否有 `voiceover_audio`
- `selected_assets` 中是否有 `voiceover_script`

只要 TTS 没成功（voiceover_audio 不存在），validate 直接 fail，blocker 明确写 `missing asset: voiceover_audio`。不允许跳过这个检查。

## 4. subtitle_srt / subtitle_ass 未来如何入库

成功生成后，通过 `asset_promoter` 执行：

```bash
python -m modules.pipeline.asset_promoter promote \
  --project delta_yolo \
  --episode ep03 \
  --workflow delta_yolo_subtitle \
  --latest-success
```

产物会复制到：

```
storage/library/generated/subtitles/delta_yolo/ep03/{subtitle_run_id}/
  subtitles.srt
  subtitles.ass
  subtitle_manifest.json
  subtitle_check_report.md
```

并更新 `assets.yaml` 的 `selected_assets`，新增：

- `subtitle_srt`
- `subtitle_ass`
- `subtitle_manifest`

## 5. 不允许 mock/test/demo/rejected 字幕进入正式资产

`subtitle_runner` 在执行前会检查：

- 输入文件名是否包含 `mock / test / demo / rejected`
- 如果包含，直接 fail，不生成任何输出

`subtitle_checker.check_no_forbidden_files()` 负责这个检查，对所有输入路径执行。

## 6. TTS 成功后如何重新运行字幕 workflow

**第一步：确认 TTS 已成功**

```bash
python -m modules.pipeline.workflow_planner validate \
  --project delta_yolo --episode ep03 --workflow delta_yolo_tts
```

**第二步：确认 voiceover_audio 已登记**

```bash
python -m modules.pipeline.asset_registry list \
  --project delta_yolo --episode ep03
```

确认 `selected_assets` 中有 `voiceover_audio` 且 `status: selected`。

**第三步：validate subtitle workflow**

```bash
python -m modules.pipeline.workflow_planner validate \
  --project delta_yolo --episode ep03 --workflow delta_yolo_subtitle
```

期望结果：`overall: pass`

**第四步：plan subtitle workflow**

```bash
python -m modules.pipeline.workflow_planner plan \
  --project delta_yolo --episode ep03 --workflow delta_yolo_subtitle
```

确认 `can_run: true`，`action: run_fresh`。

**第五步：运行**

```bash
python -m modules.subtitle_lab.subtitle_runner run \
  --project delta_yolo --episode ep03
```

**第六步：promote**

```bash
python -m modules.pipeline.asset_promoter promote \
  --project delta_yolo --episode ep03 \
  --workflow delta_yolo_subtitle --latest-success
```

## 当前状态

```
delta_yolo_subtitle validate: fail
blocker: missing asset: voiceover_audio
原因: GPT-SoVITS 未启动，TTS workflow 未完成
```

等待 GPT-SoVITS 启动 → TTS 重跑 → voiceover_audio 入库 → 重新运行 subtitle workflow。
