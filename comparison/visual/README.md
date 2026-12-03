# Coding Agent 图解实验室

下载并在浏览器中打开 [index.html](index.html)。约 13 MiB 的单文件阅读器内嵌 12 张 Archify 交互图、研究细读及本地实验记录。浏览图谱和下载单图可完全离线；源码链接指向上游固定提交。

## 阅读入口

| 产品 | 架构 | 同一个修复任务的时序 | 证据范围 |
|---|---|---|---|
| Codex CLI | [本地运行时](index.html#architecture/codex) | [请求与执行](index.html#sequence/codex) | 11 月开发快照 |
| Claude Code | [运行入口与工具](index.html#architecture/claude) | [查询循环](index.html#sequence/claude) | 11 月研究用非官方还原，声明 2.1.88 |
| Pi | [会话树与循环](index.html#architecture/pi) | [从输入到结果回填](index.html#sequence/pi) | 官方标签 v1.8.0 |
| DeepSeek Harness | [headless 插件组合](index.html#architecture/dsh) | [turn、step 与工具批次](index.html#sequence/dsh) | 官方预览标签 0.2.3-alpha.3 |

从“整体架构”或“一次工程任务”顶部选择产品。点击图中节点查看源码。在“设计取舍对照”中搜索机制或维度，点证据编号打开来源抽屉。手机上可横向滑动对照表，图内可拖动或缩放查看远端节点。各图工具栏支持全屏阅读、下载独立 HTML；图内查看器另提供主题、缩放与导出。

其余四张图分别解释[上下文流转](index.html#context)、[权限关卡](index.html#permissions)、[工具与会话恢复](index.html#recovery)及 [Mini Coding Agent 架构](index.html#mini)。恢复章节另附三种中断位置的实验表，点击 `E-recovery-probe` 可离线查看原始 JSON。

## 构建与证据

```bash
python3 comparison/visual/build.py
```

以上命令从仓库根目录运行。模板、CSS 和 JavaScript 位于 `src/`，可视化内容和固定来源位于 [visual-content.json](../visual-content.json)。`.archify/` 内的每个图目录包含可编辑的 `candidate.json`、独立 HTML 与校验回执。

修改某张图后，从 `comparison/visual/` 用仓库固定的 Archify 3.2.0 重新生成。例如 Pi 架构图：

```bash
diagram=.archify/architecture-pi-20261204-001116
node ../../tools/archify/archify/bin/archify.mjs finalize architecture \
  "$diagram/candidate.json" "$diagram/pi.html" --quality showcase \
  --repo-root ../../pi-agent/repo --out-dir "$diagram/review-4" --json
python3 build.py
```

阅读器按 SHA-256 匹配原图和回执，优先采用同一产物已通过浏览器检查的记录。浏览器检查使用本机 Chrome 或 Chromium，可用 `ARCHIFY_CHROME` 指定可执行文件。[构建清单](manifest.json) · [Archify 许可证](ARCHIFY-LICENSE)

12 月四张新图通过全部自动化关卡。11 月八张图通过结构及严格产物检查；当时云环境的浏览器导航受策略阻止，历史回执随快照保留。整份阅读器通过 17 组 DOM 交互检查。磁盘副作用和端到端模型表现超出三组离线恢复输入的观察范围。[DOM 检查](qa/dom-interaction-check.json) · [桌面与窄屏离线浏览器检查](qa/extension-browser-check.json) · [恢复实验原始输出](../experiments/tool-result-recovery.json)
