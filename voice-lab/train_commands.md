# GPT-SoVITS 训练指引（voice-lab）

> **说明**：`train_gpt_sovits.py` 不会自动完成训练，只负责检查数据集并生成本文档。  
> 当前 **未** 在 `models/gpt_sovits_my_voice/` 中检测到已训练权重（目录里仅有占位文件）。

## 当前数据集（已就绪）

| 项 | 值 |
|----|-----|
| 可用 wav | 16 |
| 训练 / 验证 | 14 / 2 |
| 总时长 | 约 2.2 分钟（133.9 秒） |
| 说话人 | `shen_liuming` |
| 语言 | `zh` |

路径（在 `voice-lab` 目录下执行时）：

- 音频：`dataset/wavs/`
- 元数据：`dataset/metadata.list`
- 训练列表：`dataset/train.list`
- 验证列表：`dataset/val.list`
- 文本表：`dataset/transcripts.csv`

## 预训练模型

已存在，**无需重复下载**：

`../GPT-SoVITS/GPT_SoVITS/pretrained_models/`

其中包含例如 `chinese-hubert-base/pytorch_model.bin`、`s2G488k.pth`、`s1v3.ckpt` 等。

## 重要：需要完整的 GPT-SoVITS 工程

当前仓库里的 `../GPT-SoVITS` **只有** `pretrained_models`，**没有** WebUI / 训练脚本。  
请在本机克隆官方仓库（与预训练权重目录分开或合并均可）：

```bash
# 示例：克隆到与 web3-video-factory 同级
cd ..
git clone https://github.com/RVC-Boss/GPT-SoVITS.git GPT-SoVITS-full
cd GPT-SoVITS-full
# 按官方 README 安装依赖；预训练权重可指向已有目录或复制过去
```

官方文档：<https://github.com/RVC-Boss/GPT-SoVITS>

## 推荐训练流程（WebUI）

1. 启动 GPT-SoVITS WebUI（以你克隆版本 README 为准），例如：
   ```bash
   python webui.py
   ```
2. 在 **数据集准备** 中，使用本项目的：
   - `voice-lab/dataset/wavs/` 下的 wav
   - 与 `metadata.list` 相同格式的标注（`路径|说话人|语言|文本`）
3. 完成 **1A / 1B 特征提取**（按 WebUI 当前版本步骤）。
4. 训练 **SoVITS** 与 **GPT** 两阶段（使用 `pretrained_models` 里的底模）。
5. 将导出的模型目录复制到：
   ```
   voice-lab/models/gpt_sovits_my_voice/
   ```
6. 启动 **推理 API**（默认端口常为 `9880`，与 `config.yaml` 中 `api_url` 一致）。

## 训练后测试 TTS

```bash
cd voice-lab

# 流程测试（非你的声音）
uv run python scripts/tts.py \
  --text input/script.txt \
  --output output/voice.wav \
  --provider mock

# 真实克隆（需 API 已启动且模型已放入 models/gpt_sovits_my_voice/）
uv run python scripts/tts.py \
  --text input/script.txt \
  --output output/voice.wav \
  --provider gpt_sovits_api
```

参考音频：`samples/my_ref.wav`（已从训练片段复制，用于零样本/API 参考）。

## 数据量建议

当前仅 **~2.2 分钟** 干净语音，可先跑通流程，但效果有限。  
建议继续从 `input/videos/` 提取片段，补到 **10–30 分钟** 后再训一版。

## 提醒

- 不要上传语音数据到不可信云服务。
- 不要把 wav、视频、模型权重提交进 Git。
