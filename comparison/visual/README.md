# Coding Agent 图解实验室

打开 `index.html` 即可浏览完整图解。它是约 9 MB 的独立 HTML 文件，内嵌全部 8 张 Archify 图及本地证据；无需启动服务或安装依赖。固定源码和官方文档链接需要联网。

## 阅读方式

- 左侧切换总览、整体架构、任务链、上下文、权限、恢复、对照、复现路线和证据。
- 在架构和任务章节切换 Codex / Claude；图内可点击节点读取源码位置。
- 点击上下文分层、平台或实施阶段，查看对应输入输出、边界和验收实验。
- 对照表与来源索引支持搜索；证据标签打开来源抽屉。
- 每张图均可单独打开或下载，保留 Archify 的交互与导出功能。
- 明暗主题分别由阅读器右上角和各图自己的查看器控制。

## 图表清单

| 图 | 类型 | 解释范围 |
|---|---|---|
| Codex CLI 架构 | Archify architecture | 固定开发快照源码 |
| Claude Code 架构 | Archify architecture | 非官方还原源码，声明2.1.88 |
| Codex 工程任务 | Archify sequence | 源码重建，非实测轨迹 |
| Claude 工程任务 | Archify sequence | 还原源码重建，非实测轨迹 |
| 上下文与记忆 | Archify dataflow | 概念抽象 |
| 权限关卡 | Archify workflow | 可迁移控制设计 |
| 工具与会话恢复 | Archify lifecycle | 含unknown状态的迁移设计 |
| Mini Coding Agent | Archify architecture | 最小复现架构建议 |

## 证据边界

原有研究日期为2026-11-06。Codex开发源码、稳定发布和本次alpha运行时分开标注。Claude非官方还原2.1.88不代表当前2.1.318实现，所附source map的内部一致性不等于官方发行来源认证。

完整任务链来自源码重建。Codex实际尝试止于app-server初始化，Claude CLI未安装。六组行为实验均未执行；参考修复的六项测试通过仅验证夹具。

图形尺寸、动画、连接数都不表示性能、成本、时延或成功率。

## 构建与编辑

- `src/`：阅读器HTML模板、CSS和交互逻辑。
- `../visual-content.json`：可视化内容和来源目录。
- `.archify/*/candidate.json`：8张图的可编辑结构。
- `.archify/*/*.html`：Archify原始自包含图。
- `manifest.json`：当前嵌入图的哈希、校验状态和回执路径。
- `build.py`：重新组装独立阅读器，保留图的原始字节。

从本目录执行 `python3 build.py`。它需要配套研究材料和已生成的8张HTML。图表改动应先用 Archify 3.2 的 `finalize` 按该图类型重新生成；源码图需传入对应固定commit仓库的 `--repo-root`。不要直接改生成HTML，否则原回执不再有效。

Archify来源：[tt-a1i/archify](https://github.com/tt-a1i/archify)，本次使用commit `a4065941f12be7967436261d9934784e381d423c`，Apache-2.0。其许可证见 `ARCHIFY-LICENSE`。

## 核验状态

8张图已通过结构验证、生成和strict artifact检查；源码图同时核验引用路径及固定版本。浏览器最初因容器Chromium配置异常无法启动；局部QA launcher修复启动后，文件导航仍被环境管理策略以 `ERR_BLOCKED_BY_ADMINISTRATOR` 阻止。未修改该策略，未将browser gate标为通过。

阅读器执行了14组DOM交互检查，包括所有章节、产品/平台/上下文切换、来源抽屉、搜索、实验标记和下载入口。DOM检查不验证CSS布局、字体、图内运行时或真实浏览器视觉效果。相应结果位于 `qa/dom-interaction-check.json`。浏览器失败证据与各图回执保留供后续在正常本机环境复核。
