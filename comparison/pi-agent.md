# Pi Agent 研究：一棵会话树如何支撑连续的工具调用

研究对象是 Pi coding agent（`@earendil-works/pi-coding-agent`）及同仓库的 `pi-agent-core` 和 `pi-ai`。2026-12-04 取官方标签 `v1.8.0`，提交为 `867444aa64f64a5dd69efe74a620530fa5fd37ea`。CLI、RPC 和 SDK 复用会话机制，以下用 print 入口追踪一次任务。[包与入口][P-version] · [官方接口说明][P-interfaces]

[交互架构图](visual/index.html#architecture/pi) · [工程任务时序图](visual/index.html#sequence/pi) · [四方对照](visual/index.html#compare)

## 一条请求由谁负责

| 部件 | 接收什么 | 交给下一层什么 |
|---|---|---|
| print 与 SDK | 用户输入、工作目录、设置、可选会话 | print 调用 `session.prompt`。SDK 创建或接收资源加载器和 SessionManager，再从已有分支恢复消息。[入口][P-print] · [装配][P-sdk] |
| AgentSession | 规则、会话状态、启用的工具 | 准备输入后交给 `agent.prompt`，把完成的普通消息和工具结果写入会话树。[开始运行][P-start] · [事件写入][P-event] |
| pi-agent-core | 活动消息、工具实现、循环配置 | 应用 `transformContext`，执行 `convertToLlm`，调用流式适配器。助手回复可携带工具调用。[生成请求][P-request] · [消费回复][P-loop] |
| pi-ai 与工具执行层 | 前者接模型请求，后者接模型提出的调用 | 模型运行时选用适配器。执行层按名称查找工具、校验参数、调用钩子，把执行结果放回循环。[适配器接线][P-agent] · [执行准入][P-gate] |

**一次 Pi turn 大致对应一次模型回复和随后的工具结算。** 内层循环消费工具结果与 steering；当工作本可结束时，外层再取 follow-up。`finishTurn` 可以提前收尾。如果模型因输出长度上限中断而留下工具调用，程序把这批调用转为错误结果，避免执行不完整的参数。[工具与截断分支][P-loop] · [队列与退出条件][P-queues]

## 当前叶子决定模型读到哪一段

SessionManager 用 `id` 和 `parentId` 把 JSONL 条目组织成树。从旧条目继续可以在同一文件内分支，fork 和 clone 则把选定的历史复制到另一会话文件。构造模型历史时先选当前叶子的祖先路径，再处理路径上最近的压缩条目。[会话格式与分支操作][P-sessions] · [投影实现][P-tree]

下图给出一棵示意树。若当前叶子是 E，从 C 分出的另一条路径 X 不会混入请求。压缩条目 D 指向第一条要保留的 C，因此旧消息 A、B 的内容由摘要承接。[选择与保留区间][P-tree]

```mermaid
flowchart LR
    A["A 用户任务"] --> B["B 早期回复"]
    B --> C["C 保留的用户消息"]
    C --> X["X 另一条解法"]
    C --> D["D 压缩摘要，保留起点 C"]
    D --> E["E 当前叶子"]
    E -. "为本次请求投影" .-> V["摘要 D ＋ 保留的 C ＋ 后续 E"]
```

启用自动压缩后，判断条件是 `contextTokens > contextWindow - reserveTokens`。提交摘要时一并登记 `firstKeptEntryId`，再重建上下文。原始条目仍可用于查看分支。持久化还有自己的时机：内存会话跳过文件写入，持久会话首次出现对话消息时写入已有条目，随后逐条追加。[预算判断][P-budget] · [提交压缩][P-compact] · [写盘条件][P-store]

## 从读取文件到运行测试

仓库的统一任务要求修复 `chunked(items, size)`、补充回归测试并执行 unittest。以下是一条源码允许的路径。模型的实际选招、调用次数与测试成绩均需端到端运行才能观测。[任务原文](experiments/task.txt)

1. SDK 载入全局与项目规则。资源加载器从当前目录向上查找，再按祖先到当前目录的顺序组织项目上下文。[规则加载][P-rules]
2. 默认设置列出 `read`、`bash`、`edit`、`write`。模型可以先请求读取 `src/chunking.py` 和测试；若全局指定串行或本批包含要求串行的工具，整个批次走串行路径。[默认工具][P-defaults] · [批次调度][P-batch]
3. 模型提出一项 `edit` 后，执行器校验参数，询问已注册的 `tool_call` 钩子。内置编辑器将同一路径的变更排队，在写入之前读取文件、计算替换和差异。后续模型回合可再请求 shell 运行测试。[校验与拦截][P-gate] · [扩展钩子][P-hook] · [编辑实现][P-edit]
4. 工具结果通过调用 ID 回到循环，AgentSession 记录完成的消息；模型于是能根据测试输出再次修改，或在队列清空后返回解释。[结果回填][P-loop] · [记录][P-event] · [结束判断][P-queues]

项目信任与执行权限发生在不同阶段。项目 trust 会影响本地扩展、MCP 配置等资源是否加载；默认启用上下文加载时，即使拒绝信任，目录中的指令文件仍可能进入上下文。运行时可由扩展阻止某次工具调用；实际文件和进程访问受启动 Pi 的操作系统环境约束。子 Agent 和计划模式可以通过扩展或包引入。[信任范围][P-trust] · [钩子实现][P-hook] · [官方扩展说明][P-interfaces]

## 如果上轮调用只有请求，没有结果

在 OpenAI Completions 适配路径，`transformMessages` 追踪助手提出的调用。遇到下一轮用户输入或消息列表结尾时，它为仍无结果的调用生成带原 ID、`isError: true` 的 `toolResult`。这次变换发生在请求准备阶段。[适配器调用点][P-transport] · [补齐逻辑][P-repair] · [触发边界][P-tail]

本仓库直接调用该函数。在“仅提出 read”和“已登记开始但缺结果”两组输入中，进入 Pi 适配函数的消息相同，输出都补了 `No result provided`。已含真实结果时只保留那一条，三组输入数组均保持原样。这项实验能验证发给模型的消息形状；它无法从一个缺失结果推断磁盘上是否发生过修改。[实验输入与断言](experiments/tool-result-recovery.mjs) · [实际输出](experiments/tool-result-recovery.json) · [对读 DSH 恢复](deepseek-harness.md#工具中断后如何决定能恢复什么)

<!-- fixed-source-references -->
[P-agent]: https://github.com/earendil-works/pi/blob/867444aa64f64a5dd69efe74a620530fa5fd37ea/packages/coding-agent/src/core/sdk.ts#L403-L439
[P-batch]: https://github.com/earendil-works/pi/blob/867444aa64f64a5dd69efe74a620530fa5fd37ea/packages/agent/src/agent-loop.ts#L518-L533
[P-budget]: https://github.com/earendil-works/pi/blob/867444aa64f64a5dd69efe74a620530fa5fd37ea/packages/coding-agent/src/core/compaction/compaction.ts#L264-L270
[P-compact]: https://github.com/earendil-works/pi/blob/867444aa64f64a5dd69efe74a620530fa5fd37ea/packages/coding-agent/src/core/agent-session.ts#L3064-L3082
[P-defaults]: https://github.com/earendil-works/pi/blob/867444aa64f64a5dd69efe74a620530fa5fd37ea/packages/coding-agent/src/core/settings-manager.ts#L86-L87
[P-edit]: https://github.com/earendil-works/pi/blob/867444aa64f64a5dd69efe74a620530fa5fd37ea/packages/coding-agent/src/core/tools/edit.ts#L147-L202
[P-event]: https://github.com/earendil-works/pi/blob/867444aa64f64a5dd69efe74a620530fa5fd37ea/packages/coding-agent/src/core/agent-session.ts#L1237-L1259
[P-gate]: https://github.com/earendil-works/pi/blob/867444aa64f64a5dd69efe74a620530fa5fd37ea/packages/agent/src/agent-loop.ts#L723-L766
[P-hook]: https://github.com/earendil-works/pi/blob/867444aa64f64a5dd69efe74a620530fa5fd37ea/packages/coding-agent/src/core/agent-session.ts#L739-L767
[P-interfaces]: https://github.com/earendil-works/pi/blob/867444aa64f64a5dd69efe74a620530fa5fd37ea/packages/coding-agent/README.md#L13-L21
[P-loop]: https://github.com/earendil-works/pi/blob/867444aa64f64a5dd69efe74a620530fa5fd37ea/packages/agent/src/agent-loop.ts#L250-L302
[P-print]: https://github.com/earendil-works/pi/blob/867444aa64f64a5dd69efe74a620530fa5fd37ea/packages/coding-agent/src/modes/print-mode.ts#L130-L145
[P-queues]: https://github.com/earendil-works/pi/blob/867444aa64f64a5dd69efe74a620530fa5fd37ea/packages/agent/src/agent-loop.ts#L295-L324
[P-repair]: https://github.com/earendil-works/pi/blob/867444aa64f64a5dd69efe74a620530fa5fd37ea/packages/ai/src/api/transform-messages.ts#L179-L205
[P-request]: https://github.com/earendil-works/pi/blob/867444aa64f64a5dd69efe74a620530fa5fd37ea/packages/agent/src/agent-loop.ts#L397-L417
[P-rules]: https://github.com/earendil-works/pi/blob/867444aa64f64a5dd69efe74a620530fa5fd37ea/packages/coding-agent/src/core/resource-loader.ts#L262-L303
[P-sdk]: https://github.com/earendil-works/pi/blob/867444aa64f64a5dd69efe74a620530fa5fd37ea/packages/coding-agent/src/core/sdk.ts#L191-L212
[P-sessions]: https://github.com/earendil-works/pi/blob/867444aa64f64a5dd69efe74a620530fa5fd37ea/packages/coding-agent/docs/how-pi-works.md#L25-L49
[P-start]: https://github.com/earendil-works/pi/blob/867444aa64f64a5dd69efe74a620530fa5fd37ea/packages/coding-agent/src/core/agent-session.ts#L1980-L2007
[P-store]: https://github.com/earendil-works/pi/blob/867444aa64f64a5dd69efe74a620530fa5fd37ea/packages/coding-agent/src/core/session-manager.ts#L1194-L1235
[P-tail]: https://github.com/earendil-works/pi/blob/867444aa64f64a5dd69efe74a620530fa5fd37ea/packages/ai/src/api/transform-messages.ts#L234-L255
[P-transport]: https://github.com/earendil-works/pi/blob/867444aa64f64a5dd69efe74a620530fa5fd37ea/packages/ai/src/api/openai-completions.ts#L1140-L1155
[P-tree]: https://github.com/earendil-works/pi/blob/867444aa64f64a5dd69efe74a620530fa5fd37ea/packages/coding-agent/src/core/session-manager.ts#L469-L514
[P-trust]: https://github.com/earendil-works/pi/blob/867444aa64f64a5dd69efe74a620530fa5fd37ea/packages/coding-agent/docs/security.md#L25-L57
[P-version]: https://github.com/earendil-works/pi/blob/867444aa64f64a5dd69efe74a620530fa5fd37ea/packages/coding-agent/package.json#L1-L11
