# GPT-SoVITS Service Check

## Boundary

`GPT-SoVITS` 是 external service。

- 主项目不修改 `GPT-SoVITS/` 内部文件
- 主项目只通过 `127.0.0.1:9880` 的 API 调用它
- 服务没启动时，TTS workflow 必须失败，不能回退到 `mock / test / demo / rejected` 音频

## Dependency

TTS workflow 依赖：

- `http://127.0.0.1:9880/tts`

## Check Port

可以先跑统一 guard：

```bash
python -m modules.pipeline.external_service_guard check \
  --service gpt_sovits
```

也可以跑 TTS preflight：

```bash
python -m modules.tts_lab.tts_preflight check \
  --project delta_yolo \
  --episode ep03
```

## Why Mock Is Forbidden

当 API 不可用时，主项目不能拿 `mock / test / demo / rejected` 音频顶替正式口播。

原因是：

- 这样会污染 episode 资产库
- 后续字幕、剪辑、发布 workflow 会误把假音频当正式资产
- 会破坏可复现性和质检边界

## Retry After Service Starts

当 `GPT-SoVITS` 服务已经在 `127.0.0.1:9880` 正常启动后，重新执行：

```bash
python -m modules.tts_lab.tts_runner run \
  --project delta_yolo \
  --episode ep03 \
  --script projects/delta_yolo/episodes/ep03/script.md
```
