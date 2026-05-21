# GPT-SoVITS 真实训练与推理指引

## 1. 当前数据集路径（voice-lab，已就绪）

| 用途 | 路径 |
|------|------|
| 训练 wav | `voice-lab/dataset/wavs/` |
| 文本表 | `voice-lab/dataset/transcripts.csv` |
| 元数据 | `voice-lab/dataset/metadata.list` |
| 训练列表 | `voice-lab/dataset/train.list` |
| 验证列表 | `voice-lab/dataset/val.list` |
| 构建报告 | `voice-lab/dataset/build_report.json`（16 条，约 2.2 分钟） |

## 2. GPT-SoVITS 项目路径

```
web3-video-factory/GPT-SoVITS/
├── webui.py
├── api_v2.py          # 推荐 API（端口 9880）
├── requirements.txt
└── GPT_SoVITS/
    └── pretrained_models/   # 已放回预训练权重
```

## 3. 预训练模型路径

`GPT-SoVITS/GPT_SoVITS/pretrained_models/`

当前 API 默认使用 **v2**（`gsv-v2final-pretrained/`），配置见 `GPT_SoVITS/configs/tts_infer.yaml` 的 `custom` 段。

## 4. 环境（uv，Python 3.10）

`install.sh` 依赖 conda，在 uv 下请用：

```bash
cd GPT-SoVITS
uv venv --python 3.10
uv pip install torch torchaudio
uv pip install -r extra-req.txt --no-deps
uv pip install -r requirements.txt
uv pip install torchcodec   # 加载参考音频需要
```

Mac M5：`tts_infer.yaml` 中 `custom.device` 已设为 `mps`。

## 5. WebUI 训练入口

```bash
cd GPT-SoVITS
source .venv/bin/activate   # 或直接用 .venv/bin/python
python webui.py
```

浏览器打开终端显示的本地地址（通常 `http://127.0.0.1:9874` 或类似，以终端输出为准）。

在 WebUI 中：

1. **1A/1B** 数据准备：指向 `voice-lab/dataset/wavs/` 与 `metadata.list` 格式标注
2. 特征提取 → 训练 SoVITS / GPT
3. 推理页做 zero-shot / 微调后推理

## 6. WebUI 里要填的路径

| 项 | 路径 |
|----|------|
| 音频目录 | `../voice-lab/dataset/wavs/` |
| 标注 list | `../voice-lab/dataset/metadata.list` |
| 参考音频（推理） | `../voice-lab/samples/my_ref.wav` |

## 7. 如何开始训练

1. 确认 `metadata.list` 每行格式：`绝对或相对wav路径|说话人|zh|文本`
2. 在 WebUI 按版本 README 完成 ASR/校对（你已有 transcripts，可跳过 ASR）
3. 训练 GPT 阶段 + SoVITS 阶段（数据量 2.2 分钟偏少，建议后续补数据再训）

## 8. 训练完成后模型位置

一般在 GPT-SoVITS 运行目录下，例如：

- `GPT_SoVITS/SoVITS_weights_*/`
- `GPT_SoVITS/GPT_weights_*/`

以 WebUI 导出路径为准。

## 9. 复制到 voice-lab

```bash
mkdir -p voice-lab/models/gpt_sovits_my_voice
cp -R <你的GPT权重目录>/* voice-lab/models/gpt_sovits_my_voice/
cp -R <你的SoVITS权重目录>/* voice-lab/models/gpt_sovits_my_voice/
```

目录内需有 `.pth` / `.ckpt` 等真实权重文件（不是 `.gitkeep`）。

## 10. 启动 API（zero-shot / 推理）

```bash
cd GPT-SoVITS
export NLTK_DATA="$(pwd)/nltk_data"
.venv/bin/python api_v2.py -a 127.0.0.1 -p 9880
```

确认：`http://127.0.0.1:9880/tts` 可访问。

## 11. 用 voice-lab 生成 output/voice.wav

```bash
cd voice-lab
uv run python scripts/tts.py \
  --text input/script.txt \
  --output output/voice.wav \
  --provider gpt_sovits_api
```

`config.yaml` 中：

- `gpt_sovits.api_url`: `http://127.0.0.1:9880/tts`
- `voice.reference_audio`: `samples/my_ref.wav`
- `voice.prompt_text`: 与参考音对应的文本（zero-shot 效果更好）

**mock 不算完成**；只有 `gpt_sovits_api` 成功且 API 在跑时才是真实 GPT-SoVITS 输出。
