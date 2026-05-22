# YOLO Compare Runner

`compare_runner` 的职责是比较两个已经完成的标准 YOLO run。

它只消费：

- `storage/runs/{run_id}/artifacts/yolo/*preview*.mp4`
- `storage/runs/{run_id}/artifacts/yolo/*detections*.json`

不会直接读取 `delta-yolo-analysis/output` 里的 legacy 文件。

## 为什么需要 compare_runner

在模型注册和任务注册完成后，YOLO 评测已经变成：

- 先运行标准任务
- 再对比标准任务结果

这样 compare 层才能建立在稳定输入之上，而不是建立在历史文件猜测之上。

## compare_runner 输出

每次 compare 会创建新的 compare run：

- `vertical_stack_compare.mp4`
- `side_by_side_compare_landscape.mp4`
- `compare_metrics.json`
- `compare_summary.md`
- `frame_diff_index.json`
- `selected_evidence_frames/`
- `reports/compare_report.md`

支持两种布局：

- `vertical_stack`
  - 主输出
  - 1080x1920
  - 适合短视频证据展示
- `side_by_side`
  - 技术预览
  - 适合工程比对

## 注意事项

- 当前不是准确率评测
- 当前没有 ground truth
- 当前只做 detection behavior comparison
- 后续若要做质量优化，应基于 compare 的证据帧和行为差异来推进
