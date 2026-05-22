# Output Contract

本文件定义多工作流系统中各类模块的标准输出位置。

## 通用规则

### 1. Run 级目录

每次运行必须有独立目录：

```text
storage/runs/{run_id}/
```

至少应包含：

- `manifest.json`
- `log.txt`
- `artifacts/`
- `reports/`

### 2. 最终发布出口

所有正式发布成品必须输出到：

```text
storage/exports/{project}/{episode}/
```

### 3. 禁止随机落盘

不允许脚本把正式文件随机写到项目根目录或脚本目录。

### 4. 禁止不合规音频进入正式发布

禁止以下音频进入正式输出链路：

- mock
- test
- demo
- rejected

## YOLO 输出

位置：

```text
storage/runs/{run_id}/artifacts/yolo/
```

内容包括：

- `preview_detect.mp4`
- `preview_track.mp4`
- `detections.json`
- `tracks.json`
- `extracted_frames/`
- `yolo_report.md`
- `best_config.json`

## TTS 输出

位置：

```text
storage/library/generated/tts/{project}/{episode}/{run_id}/
```

内容包括：

- `voiceover.wav`
- `voiceover.txt`
- `tts_manifest.json`
- `tts_check_report.md`

## 自动字幕输出

位置：

```text
storage/library/generated/subtitles/{project}/{episode}/{run_id}/
```

内容包括：

- `subtitles.srt`
- `subtitles.ass`
- `subtitle_manifest.json`

## 自动剪辑输出

位置：

```text
storage/runs/{run_id}/artifacts/edit/
```

内容包括：

- `timeline.json`
- `draft_preview.mp4`
- `hardsub_preview.mp4`
- `edit_report.md`
- `render_manifest.json`

## 最终发布输出

位置：

```text
storage/exports/{project}/{episode}/
```

内容包括：

- `final_hardsub.mp4`
- `final_clean.mp4`
- `cover.png`
- `publish_note.md`
- `export_manifest.json`

## Legacy 与 External 约束

- `delta-yolo-analysis/` 旧目录暂时作为 legacy 保留
- `voice-lab/` 暂时作为 legacy / experimental 保留，不参与正式 pipeline
- `GPT-SoVITS/` 作为 external service，只允许 API 调用，不允许主 pipeline 修改其内部文件
