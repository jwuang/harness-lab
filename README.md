# Harness Lab

研究 Codex CLI、Claude Code、Pi Agent（Pi coding agent）和 DeepSeek Harness（DSH）如何组织模型循环、构建上下文、执行工具，以及在中断后恢复工程任务。

Codex 与 Claude 的基线研究完成于 **2026-11-06**，整理入库于 11 月 9 日。**2026-12-04** 的补充研究固定 Pi v1.8.0 与 DSH 0.2.3-alpha.3 两个官方源码标签。报告按快照解释行为。

## 从这里开始

| 想看什么 | 入口 |
|---|---|
| 四种 Harness 的研究结论与对照 | [中文主报告](comparison/REPORT.md) |
| Pi 怎样从活动分支构造下一次请求 | [Pi 源码细读](comparison/pi-agent.md) |
| DSH 的插件怎样协作执行工具并恢复会话 | [DeepSeek Harness 源码细读](comparison/deepseek-harness.md) |
| 可离线切换四种产品的 12 张交互图 | [下载独立 HTML](comparison/visual/index.html?raw=true) · [阅读与编辑说明](comparison/visual/README.md) |
| 图谱、报告、实验与证据包 | [下载 12 月 ZIP](harness-visual-atlas-2026-12-04.zip?raw=true) · [11 月图谱归档](harness-visual-atlas-2026-11-06.zip?raw=true) |
| 对照实验怎样复现 | [实际观察](comparison/experiments.md) · [12 月恢复实验输出](comparison/experiments/tool-result-recovery.json) · [11 月行为实验步骤](comparison/experiments/RUNBOOK.md) |

下载 HTML 后用本机浏览器打开。在“整体架构”和“一次工程任务”间切换，可以追踪同一个 `chunked` 修复任务怎样经过模型、工具与会话记录。“设计取舍对照”可搜索 11 个维度；“失败与恢复”给出三个中断位置的实际函数输出。图表与本地证据已嵌入，访问上游源码链接需要联网。

## 固定源码

```bash
git clone --recurse-submodules https://github.com/jwuang/harness-lab.git
cd harness-lab
```

已有工作区可执行 `git submodule update --init --recursive`。每个目录对应的完整 SHA 记录在 [sources.lock.json](sources.lock.json)。

| 目录 | 上游 | 固定提交 | 用途 |
|---|---|---|---|
| `codex/repo/` | [openai/codex](https://github.com/openai/codex) | `ad1dbba32db4` | 开发快照 |
| `claude-code/repo/` | [anthropics/claude-code](https://github.com/anthropics/claude-code) | `90380efca7f9` | 官方公开资料 |
| `claude-code/sourcemap/` | [jwuang/claude-code-sourcemap](https://github.com/jwuang/claude-code-sourcemap) | `a8a678cb6244` | 第三方还原，声明 2.1.88 |
| `pi-agent/repo/` | [earendil-works/pi](https://github.com/earendil-works/pi) | `867444aa64f6` | 官方标签 v1.8.0 |
| `deepseek-harness/repo/` | [deepseek-ai/deepseek-harness](https://github.com/deepseek-ai/deepseek-harness) | `841f76d3c519` | 官方预览标签 dsh-v0.2.3-alpha.3 |
| `tools/archify/` | [tt-a1i/archify](https://github.com/tt-a1i/archify) | `a4065941f12b` | 图表生成器 3.2.0 |

Claude 还原源码位于 `claude-code/sourcemap/restored-src/src/`。11 月查询日的公开发行版本为 2.1.318；实现分析仅覆盖还原库声明的 2.1.88 快照。[来源核验](comparison/evidence/sourcemap-provenance-check.json)

## 本地复现

单独阅读图谱无需安装依赖。从根目录可重新组装 HTML、核对报告链接、运行恢复实验：

```bash
python3 comparison/visual/build.py
python3 comparison/evidence/build_report_refs.py
bun --no-install comparison/experiments/tool-result-recovery.mjs
```

只研究 12 月新增部分时，初始化 `pi-agent/repo` 和 `deepseek-harness/repo` 即可，并给引用检查命令添加 `--extension-only`。恢复实验使用 Bun 1.3.14，直接导入两个子模块中的实现，在合成历史上执行，不需要模型账号。11 月的 CLI 实验使用独立 Git 夹具，可通过 `python3 comparison/experiments/init-fixtures.py` 准备目录。[实验条件与原始记录](comparison/experiments.md)

## 材料与验证

- `comparison/` 包含主报告、四个项目的细读和证据目录；`experiments/` 保存统一任务、参考修复、实验脚本与输出。11 月云端环境另见 [environment.json](environment.json)。
- 12 月逐段核对 56 个官方源码或随版本文档引用。三个合成中断位置分别覆盖“只有提议”“已登记开始”“已有结果”。四条完整任务时序均为源码重建。11 月 Codex 启动止于 app-server 初始化，Claude CLI 未安装，六组 CLI 行为实验仍待执行。[固定引用](comparison/evidence/extension-reference-check.json) · [实验报告](comparison/experiments.md)
- 图谱包含四张架构图、四张任务时序图，以及上下文、权限、恢复、最小 Agent 四张专题图。新增四图通过结构、来源、严格产物和 Chromium 浏览器检查。此前八图的历史回执保留原环境导航受阻的记录。[图表清单与哈希](comparison/visual/manifest.json) · [阅读器 DOM 检查](comparison/visual/qa/dom-interaction-check.json) · [离线桌面与窄屏检查](comparison/visual/qa/extension-browser-check.json)

来源代码和资料的版权与许可证归各自权利人。图表生成器的许可证见 [ARCHIFY-LICENSE](comparison/visual/ARCHIFY-LICENSE)。
