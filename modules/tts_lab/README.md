# TTS Lab

标准 TTS 产线只通过 external `GPT-SoVITS` API 调用，不允许修改 `GPT-SoVITS/` 内部文件。

## Run

```bash
python -m modules.tts_lab.tts_runner run \
  --project delta_yolo \
  --episode ep03 \
  --script projects/delta_yolo/episodes/ep03/script.md
```

## Outputs

- `storage/runs/{tts_run_id}/artifacts/tts/`
- `storage/library/generated/tts/{project}/{episode}/{tts_run_id}/`
- `projects/{project}/episodes/{episode}/assets.yaml`
