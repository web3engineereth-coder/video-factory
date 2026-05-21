# voice-lab

从我自己的历史视频提取声音，用 **GPT-SoVITS** 生成口播音频（zero-shot / 微调均可）。

## 安全边界

- 只使用本人声音
- 不克隆第三方声音
- 不上传声音到未知云服务

## 环境（uv）

```bash
cd voice-lab
uv sync
uv run python scripts/check_env.py
uv run python scripts/check_transcripts.py
```

数据集已准备好时，无需重新抽音频或重新切分。

## 一、数据集（已就绪时跳过）

| 路径 | 说明 |
|------|------|
| `dataset/wavs/` | 训练/参考用 wav |
| `dataset/transcripts.csv` | `filename,text` |
| `dataset/metadata.list` | GPT-SoVITS 标注格式 |
| `dataset/train.list` / `val.list` | 训练/验证列表 |

检查（只读）：

```bash
uv run python scripts/check_transcripts.py
```

构建列表（仅在更新 csv 后）：

```bash
uv run python scripts/build_dataset.py
```

## 二、启动 GPT-SoVITS API（真实口播必做）

完整框架在 `../GPT-SoVITS/`（需含 `webui.py`、`api_v2.py`）。

```bash
cd ../GPT-SoVITS
uv venv --python 3.10
uv pip install torch torchaudio
uv pip install -r extra-req.txt --no-deps
uv pip install -r requirements.txt
uv pip install torchcodec

export NLTK_DATA="$(pwd)/nltk_data"
.venv/bin/python api_v2.py -a 127.0.0.1 -p 9880
```

保持该终端运行。API 地址：`http://127.0.0.1:9880/tts`

参考音：`samples/my_ref.wav`（zero-shot）  
参考文本：必须与参考音**逐字对应** → `voice.prompt_text`（可用 `reference_segment` 自动从 `transcripts.csv` 读取）

同步参考音（换一段更干净的素材）：

```bash
uv run python scripts/sync_reference.py --segment raw_seg_0001.wav
uv run python scripts/diagnose_tts.py
```

## 三、生成口播（默认真实 API，不是 mock）

### 短文本 → `output/voice.wav`

**推荐**：合成文案与参考音同一主题（如 `input/script_web3.txt`），更像你的口播：

```bash
cd voice-lab
uv run python scripts/run_tts.py --text input/script_web3.txt --output output/voice_web3.wav
```

默认 `input/script.txt`：

```bash
uv run python scripts/run_tts.py
```

等价于：

```bash
uv run python scripts/tts.py \
  --text input/script.txt \
  --output output/voice.wav \
  --provider gpt_sovits_api
```

### 长文本 → `output/voice_long.wav`

长稿放在 `input/script_long.txt`（或任意文本文件）：

```bash
uv run python scripts/run_tts.py --long --text input/script_long.txt
```

行为：

1. 仅当全文超过 `tts.max_chunk_chars`（默认 200 字）时才切段
2. 换行会先**合并**进同一段，不会因为多行就拆成多次 API
3. 超长时再按句号等切分，生成 `output/segments/seg_*.wav` 后合并

zero-shot 下 **单次 API、短句、且与 `prompt_text` 一致** 时最像你本人；长稿/Web3 若仍不像，需要微调或按句分段单独生成再拼接。

强制切段：

```bash
uv run python scripts/tts.py --text input/script.txt --output output/voice.wav --auto-split
```

禁止切段（整段一次合成，过长可能失败）：

```bash
uv run python scripts/run_tts.py --no-split
```

配置见 `config.yaml`：

- `tts.auto_split`：是否自动切段（默认 `true`）
- `tts.max_chunk_chars`：每段最大字数（默认 `200`）
- `tts.segment_gap_seconds`：段间静音秒数（默认 `0.15`）
- `gpt_sovits_api.seed`：固定随机种子，多段时音色更稳定
- `gpt_sovits_api.use_aux_reference`：默认 `false`（aux 参考在 zero-shot 易拉偏）

## 四、mock（仅测试链路）

```bash
uv run python scripts/run_tts.py --mock
```

**mock 不是我的声音**，不能当作成品。

## 五、微调（可选）

数据已在 `dataset/` 时，在 GPT-SoVITS WebUI 中训练即可，无需在 voice-lab 重新抽音频。

```bash
cd ../GPT-SoVITS
.venv/bin/python webui.py
```

详见 `train_real_gpt_sovits.md`、`train_commands.md`。

## 六、从零处理视频（仅在没有 dataset 时）

```bash
uv run python scripts/batch_extract_audio.py
uv run python scripts/split_audio.py
uv run python scripts/filter_segments.py
uv run python scripts/transcribe_segments.py
# 编辑 dataset/transcripts.csv
uv run python scripts/build_dataset.py
```

## 质量建议

1. 参考音尽量干净、仅本人说话  
2. `prompt_text` 与参考音内容一致，zero-shot 更稳  
3. 长文本用 `--long`，避免单次请求过长  
4. 合成前确认 API 进程在跑，否则会报连接错误  

## 验收

- `output/voice.wav` 或 `output/voice_long.wav` 存在  
- 由 `gpt_sovits_api` 生成（非 mock）  
- 可用系统播放器试听  
