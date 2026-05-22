# TTS Workflow

`delta_yolo_tts` 负责从 episode 的 `script.md` 生成标准 `voiceover.wav`，并把结果登记为 episode 可复用资产。

## Principles

- 只通过 `GPT-SoVITS` API 调用 external service
- 不修改 `GPT-SoVITS/` 内部文件
- 不使用 `mock / test / demo / rejected` 音频作为正式输出
- 不直接进入 `storage/exports`

## Standard Run

```bash
python -m modules.tts_lab.tts_runner run \
  --project delta_yolo \
  --episode ep03 \
  --script projects/delta_yolo/episodes/ep03/script.md
```

## Episode Asset Registration

成功后会更新：

- `projects/delta_yolo/episodes/ep03/assets.yaml`

新增：

- `voiceover_audio`
- `voiceover_script`
- `tts_manifest`
