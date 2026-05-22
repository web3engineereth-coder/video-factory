# External Services

本目录用于声明主项目依赖但不由主项目直接维护的外部服务。

## GPT-SoVITS

当前仓库中的 `GPT-SoVITS/` 视为 external service。

约束如下：

- 不移动 `GPT-SoVITS/` 内部文件
- 不由主项目 pipeline 直接修改 `GPT-SoVITS/` 内部文件
- 主项目只通过 API 调用 GPT-SoVITS
- 若未来替换 TTS 实现，应通过接口替换，而不是改写 `GPT-SoVITS/` 内部逻辑

这意味着：

- `voice-lab/` 可以继续保留既有训练与推理逻辑
- 主项目结构治理阶段不触碰 `GPT-SoVITS/` 内部实现
