# External Services

当前主项目会依赖少量 external service，例如：

- `GPT-SoVITS`

这些服务的原则是：

- 主 pipeline 只能调用 API
- 不允许修改 external service 内部文件
- 不允许把 external service 目录当作主项目工作目录
- 服务不可用时必须明确失败，不能伪造结果

统一配置在：

- `configs/external_services.yaml`

统一检查入口：

```bash
python -m modules.pipeline.external_service_guard check --service gpt_sovits
```
