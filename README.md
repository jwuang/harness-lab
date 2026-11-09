# Harness Lab

研究 OpenAI Codex CLI 与 Anthropic Claude Code：一个基础 Agent Loop 如何借助上下文管理、工具执行、权限与会话状态，持续完成软件工程任务。

研究日期为 **2026-11-06**，整理入库于 **2026-11-09**。报告和图解使用固定源码快照；发行版本信息保留当日查询结果。

## 从这里开始

| 内容 | 入口 |
|---|---|
| 中文完整研究报告 | [REPORT.md](comparison/REPORT.md) |
| 离线交互式图解 | [下载 HTML](comparison/visual/index.html?raw=true) · [阅读与编辑说明](comparison/visual/README.md) |
| 图解、候选 JSON、实验与证据完整包 | [下载 ZIP](harness-visual-atlas-2026-11-06.zip?raw=true) |
| 实验实际结果 | [experiments.md](comparison/experiments.md) |
| 六组待执行实验的复现步骤 | [RUNBOOK.md](comparison/experiments/RUNBOOK.md) |
| 固定源码与工具版本 | [sources.lock.json](sources.lock.json) |

交互图解是一个自包含 HTML，下载后在本机浏览器打开即可离线使用。包含 8 张 Archify 图：两套架构、两套任务时序、上下文流转、权限关卡、恢复状态和 Mini Coding Agent 架构。支持产品切换、证据查询、图内交互及图表下载；访问外部源码和官方文档链接需要联网。

## 克隆研究资料与全部参考源码

```bash
git clone --recurse-submodules https://github.com/jwuang/harness-lab.git
cd harness-lab
```

已经普通克隆的工作区可补齐源码：

```bash
git submodule update --init --recursive
```

研究源码和 Archify 通过 Git submodule 固定到实际使用的提交：

| 目录 | 来源 | 固定 commit |
|---|---|---|
| `codex/repo/` | [openai/codex](https://github.com/openai/codex) | `ad1dbba32db4b0204d2f769c762f329dc37c8895` |
| `claude-code/repo/` | [anthropics/claude-code](https://github.com/anthropics/claude-code) | `90380efca7f9d73e206fac453f841b6acd664f4d` |
| `claude-code/sourcemap/` | [jwuang/claude-code-sourcemap](https://github.com/jwuang/claude-code-sourcemap) | `a8a678cb6244e6770e1e421767ff0987a1d95549` |
| `tools/archify/` | [tt-a1i/archify](https://github.com/tt-a1i/archify) | `a4065941f12be7967436261d9934784e381d423c` |

Claude 学习源码位于 `claude-code/sourcemap/restored-src/src/`。其仓库声明版本为 2.1.88，属于非官方 source map 还原；研究保留了来源认证限制，不将它等同于当日公开发行 2.1.318 的实现。官方公开仓库也不被视作完整运行时已经开源的证据。

## 仓库结构

```text
comparison/
  REPORT.md                    主报告，8个章节与固定源码引用
  codex-*.md                   Codex 源码细读
  claude-*.md                  Claude 还原源码细读
  official-docs*.txt / .md      当日官方文档抽取与核验
  evidence/                    发布查询、来源核验与检查记录
  experiments/                 合成仓库、参考修复、日志和复现步骤
  visual-content.json          图解内容与来源目录
  visual/
    index.html                 可离线使用的交互阅读器
    src/                       HTML 模板、CSS、JavaScript
    .archify/                  8张图的候选JSON、独立HTML及校验回执
    build.py                   重新组装阅读器
    manifest.json              图表哈希及检查状态
codex/                         固定源码、笔记和实验位置
claude-code/                   官方材料、还原源码、笔记和实验位置
tools/archify/                  固定版本的图表渲染工具
```

原始云端环境记录在 [environment.json](environment.json)。其中绝对路径和工具状态是研究时的快照，不代表克隆者的环境。

## 本地使用与复现

阅读器无需安装依赖。重新组装 HTML：

```bash
python3 comparison/visual/build.py
```

在已获取源码子模块的工作区，核对主报告引用路径和行号：

```bash
python3 comparison/evidence/build_report_refs.py
```

准备独立的实验 Git 根目录后，按 RUNBOOK 运行相应实验：

```bash
python3 comparison/experiments/init-fixtures.py
```

此步骤只初始化三个合成实验目录的本地 Git 元数据，不调用模型。模型实验需另行安装官方 CLI、配置认证并记录实际模型、权限和成本条件。Windows 11 用户可先在 WSL2 的 Linux 文件系统中复现；原生 Windows 与 WSL2 的沙箱差异在报告中单列。

## 证据和验证状态

- 报告区分固定官方源码、第三方还原源码、官方文档、实际实验、合理推断与未知项。
- 两套完整任务链均为源码重建。本次 Codex 启动因只读运行目录失败，未产生模型／工具轨迹；Claude CLI 未安装。六组行为实验均未执行。参考修复的六项测试通过只验证夹具。
- 8 张图通过结构／来源（适用图）及严格产物检查；阅读器通过 14 组 DOM 交互检查。
- 云环境的浏览器导航被管理策略阻断，视觉验收未完成；失败记录与校验回执均保留。图形不表达实测性能、时延或成功率。

来源代码和资料的版权与许可证归各自权利人；Archify 的 Apache-2.0 许可证副本见 [ARCHIFY-LICENSE](comparison/visual/ARCHIFY-LICENSE)。
