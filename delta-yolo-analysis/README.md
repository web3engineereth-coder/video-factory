# delta-yolo-analysis

离线分析《三角洲》录播，用 **预训练 YOLO** 画框，再自动剪辑成可发布竖屏短视频。

**只做推理与剪辑，不训练 YOLO / 不训练 TTS / 不碰 voice-lab 训练 / 不碰 web3-video-factory 主流程。**

---

## 目录结构

```
delta-yolo-analysis/
├── input/
│   ├── video_01.mp4          # 示例 1（可指向已有录播）
│   └── video_02.mp4          # 示例 2
├── output/
│   ├── video_01/
│   │   ├── annotated.mp4     # YOLO 带框视频
│   │   ├── report.json
│   │   ├── voiceover_script.txt
│   │   ├── voiceover.wav     # 可选：手动录音或从 voice-lab 复制
│   │   ├── subtitles.srt     # 可选
│   │   ├── final.mp4
│   │   └── edit_report.json
│   └── video_02/
│       └── …
├── bgm/
│   └── bgm.mp3               # 本地动感 BGM（不下载）
├── scripts/
│   ├── analyze_video.py      # YOLO 推理
│   ├── edit_delta_video.py   # 剪辑 / 加速 / BGM / 口播 / 字幕
│   ├── make_voiceover.py     # 口播文案（不强制 TTS）
│   └── run_pipeline.py       # 一键批量
└── README.md
```

---

## 1. 准备素材

```bash
# 两个录播（也可用符号链接指向已有 hash 文件名）
input/video_01.mp4
input/video_02.mp4

# 本地 BGM（可选，没有则跳过 BGM，见 edit_report.json）
bgm/bgm.mp3
```

---

## 2. 安装

```bash
cd delta-yolo-analysis
uv sync
```

需要系统已安装 **ffmpeg** / **ffprobe**（剪辑用）。

---

## 3. 发布成片（推荐）

合并两个示例视频为 **一条** 可发布短视频：

```bash
uv run python scripts/run_publish_edit.py
```

输出（唯一验收文件）：

- `output/final_publish.mp4` — 约 45s，1080×1920，1.25× 加速，结构化剪辑
- `output/voiceover_script.txt` — 正式口播文案
- `output/subtitles.srt` — 字幕时间轴
- `output/edit_report.json` — BGM / 口播 / YOLO 状态

成片结构：钩子 → 视频1展示 → 视频2展示 → 交叉剪辑 → 结论 → 收尾。

请自备：

- `bgm/bgm.mp3`（无则跳过 BGM，`edit_report.json` 会提示）
- `output/voiceover.wav`（正式录音；若无则尝试复制 `voice-lab/output/voice.wav`，并标记可能不匹配文案）

加 BGM / 换口播后重跑：

```bash
uv run python scripts/run_publish_edit.py --reuse-merged
```

---

## 4. 分步测试流水线（旧）

```bash
uv run python scripts/run_pipeline.py
```

流程（每个 `input/video_xx.mp4` 对应 `output/video_xx/`）：

1. 若已有 `output/video_xx/annotated.mp4` → **跳过 YOLO**
2. 否则 → `analyze_video.py` 生成 `annotated.mp4` + `report.json`
3. `make_voiceover.py` → `voiceover_script.txt`；若存在 `../voice-lab/output/voice.wav` 则复制为 `voiceover.wav`（**不用 mock / 不强制 TTS**）
4. `edit_delta_video.py` → 竖屏 `final.mp4` + `edit_report.json`

旧版扁平输出 `output/<hash>_annotated.mp4` 会在首次运行时**迁移/链接**到 `output/video_01/`（不删除原文件）。

---

## 4. 单独命令

### YOLO 分析（仅推理）

```bash
uv run python scripts/analyze_video.py \
  --input input/video_02.mp4 \
  --output output/video_02/annotated.mp4 \
  --report output/video_02/report.json \
  --model yolov8n.pt \
  --conf 0.35 \
  --device mps
```

- 仅保留 COCO 类别：`person`, `car`, `truck`, `motorcycle`, `bicycle`
- MPS 报错时自动降级 CPU
- `report.json` 中注明：**当前是 COCO person，不是游戏内真正 enemy**

### 口播文案

```bash
uv run python scripts/make_voiceover.py \
  --video input/video_01.mp4 \
  --report output/video_01/report.json \
  --output-dir output/video_01
```

手动录音后保存为：`output/video_xx/voiceover.wav`

### 剪辑成片

```bash
uv run python scripts/edit_delta_video.py \
  --input input/video_01.mp4 \
  --annotated output/video_01/annotated.mp4 \
  --output output/video_01/final.mp4 \
  --voiceover output/video_01/voiceover.wav \
  --speed 1.15
```

默认：加速 1.15×，游戏原声 0.25，BGM 0.18，口播 1.0，输出 **1080×1920** 竖屏。  
有 `subtitles.srt` 时烧录白字黑边字幕。

---

## 5. 验收清单

| 项 | 说明 |
|----|------|
| `output/video_01/final.mp4` | 视频 1 成片 |
| `output/video_02/final.mp4` | 视频 2 成片（无 annotated 时自动跑 YOLO） |
| 视频 1 已有 annotated | 不重复跑 YOLO |
| 带框画面 | 优先剪 `annotated.mp4` |
| 加速 + BGM + 口播 | 见 `edit_report.json` |
| 口播 | 至少 `voiceover_script.txt` |

---

## 6. 明确不做的事

- 不训练 YOLO / enemy 模型  
- 不训练 TTS，不碰 voice-lab 训练逻辑  
- 不删除 `input/` 原视频  
- 不下载 BGM  
- 不用 mock 语音冒充你的声音  

抽帧、自定义训练脚本（`extract_frames.py`, `train_custom.py` 等）仍保留供后续 enemy 标注实验，**本流水线不会调用训练**。

---

## 7. Delta force **player_v1** 模型（Roboflow）

识别游戏画面中的 **player**（角色/人形）。**不是 enemy 模型**，不判断敌我，仅离线分析。

### 环境

```bash
cd delta-yolo-analysis
uv sync
export ROBOFLOW_API_KEY="你的密钥"   # 不要写进代码或提交 git
```

可选覆盖 Roboflow 项目（默认与页面一致）：

```bash
export ROBOFLOW_WORKSPACE="yolov8-kaoxh"
export ROBOFLOW_PROJECT="delta-force-a6yrz-ifn4r"
export ROBOFLOW_VERSION="1"
```

### 1. 下载数据集

```bash
cd delta-yolo-analysis
uv run python scripts/download_delta_force_player.py
```

与 Roboflow 官方一致：`version.download("yolov8")`，解压到当前目录下的 `项目名-版本` 文件夹，再整理到 `datasets_raw/delta-force-player-1487/`。

也可用官方几行代码（在 `delta-yolo-analysis` 目录执行），下载后：

```bash
uv run python scripts/import_player_dataset.py --source ./Delta-Force-1
```

（文件夹名以 Roboflow 实际输出为准，见 `dataset.location`）

输出：`datasets_raw/delta-force-player-1487/`（含 `data.yaml`、`train/valid/test`）

脚本会自动重试 SSL/连接类错误（最多 5 次）。若仍失败，可在 Roboflow 网页 **Export → YOLOv8** 下载 zip 后手动导入：

```bash
uv run python scripts/import_player_dataset.py --source /path/to/unzipped
```

运行前建议在 `delta-yolo-analysis` 目录执行，并 `unset VIRTUAL_ENV`（避免误用 `voice-lab/.venv`）。

### 2. 检查数据集

```bash
uv run python scripts/inspect_datasets.py
```

输出：`output/dataset_inspect_report.md`、`output/dataset_inspect_report.json`  
Delta force 应只有 class：**player**

### 3. 合并为 player_merged

```bash
uv run python scripts/merge_datasets.py --mode player
```

输出：`datasets/player_merged/data.yaml`

### 4. 训练 player_v1

```bash
uv run python scripts/train_player_model.py
```

权重：`runs/player/player_v1/weights/best.pt`（优先 MPS，不可用则 CPU）

### 5. 预测录播

```bash
uv run python scripts/predict_video.py \
  --model runs/player/player_v1/weights/best.pt \
  --input input/video_01.mp4 \
  --output output/player_video_01.mp4
```

报告：`output/player_video_01_report.json`  
若 `best.pt` 不存在会直接报错，**不会**用 `yolov8n.pt` 冒充。

### 验收文件

| 路径 | 说明 |
|------|------|
| `datasets_raw/delta-force-player-1487/data.yaml` | Roboflow 原始集 |
| `output/dataset_inspect_report.md` | 检查报告 |
| `datasets/player_merged/data.yaml` | 训练用合并集 |
| `runs/player/player_v1/weights/best.pt` | player_v1 权重 |
| `output/player_video_01.mp4` | 带 player 框的预测视频 |

---

## 免责声明

仅供离线分析、技术学习与反作弊科普，不得用于游戏内实时辅助或外挂。
