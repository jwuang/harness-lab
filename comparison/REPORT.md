# 从 Agent Loop 到 Coding Agent：Codex CLI、Claude Code、Pi 与 DeepSeek Harness

Codex CLI 与 Claude Code 的基线研究日期为 2026-11-06 UTC。Pi 与 DeepSeek Harness 的补充研究日期为 2026-12-04。阅读对象：具有 Python 后端、JavaScript 前端经验，准备实现自己的 Agent 的工程师。本报告重点是 CLI 的可验证机制，不评价哪个模型“更聪明”。

交互图解：[Coding Agent 图解实验室](visual/index.html) · [图表与编辑说明](visual/README.md)。

第 1 至 8 节保留 11 月基线的版本和实验条件。第 9 节把四种实现置于同一张对照表。12 月新增两篇源码细读、四张交互图和一项工具结果恢复实验。[Pi 细读](pi-agent.md) · [DeepSeek Harness 细读](deepseek-harness.md)

## 1. 核心结论

**Coding Agent 的关键增量，是围绕模型循环建立可控的执行与状态系统。** 模型负责提出操作和解释结果；Harness 决定请求里有什么、工具能否执行、如何记录结果、什么时候继续或停止，以及中断后还能恢复什么。这种分工在 Codex 的 `run_turn`/`ToolOrchestrator` 和 Claude 还原快照的 `queryLoop`/`checkPermissionsAndCallTool` 中均可直接定位。【源码证实 C / 还原源码证实 R：[C-loop]、[C-policy]、[R-loop]、[R-exec]】

最值得学习的五点：

1. **控制权分层。** 工具选择通常来自模型；工具目录、参数校验、审批、并发和取消来自程序；系统调用权限来自 OS；模型生成、服务端缓存及远端 MCP 的内部行为属于外部服务。自然语言规则不能代替权限检查。【C/R：[C-tools]、[C-policy]、[R-exec]、[R-policy]】
2. **原始记录与工作上下文分离。** Codex 的 rollout 与 live history、Claude 的 JSONL transcript 与活动消息链都不是同一个对象。保存更多历史不意味着每次都把它发给模型。【C/R：[C-history]、[C-record]、[R-session]、[R-api]】
3. **压缩是一项状态迁移。** 需要保留目标、未完成工作、工具配对、文件与任务状态；摘要只是其中一部分。只把历史替换成“请总结”很容易丢掉恢复必需的信息。【C/R：[C-compact]、[R-compact]】
4. **执行协议比多加工具更重要。** 读写校验、有限输出、错误回填、进程句柄与取消机制，让一次工具调用成为可管理的操作。尤其值得复现 Claude 还原实现的防过期编辑，以及两者的 call/result 配对。【C/R：[C-history]、[C-exec]、[R-edit]、[R-api]】
5. **连续性不是无条件重放。** resume 可以恢复会话语义状态，但不能据此承诺复活 OS 进程、回滚远端副作用或实现 exactly-once。恢复后仍要检查仓库和任务的真实状态。【C/R + 合理推断：[C-resume]、[C-process]、[R-resume]、[R-task]】

### 研究对象、版本与证据等级

| 对象 | 已核验版本或提交 | 本报告如何使用 |
|---|---|---|
| Codex 最新稳定发行 | **0.167.0**；tag `rust-v0.167.0` → `086ccc833bc9cf01024ad2dd6af7dbd421b6bf9a`；2026-11-06 发布 | GitHub Release 与 npm latest 一致；用于发布基线，不把它等同后述开发快照。[官方发布][D-c-release] |
| Codex 静态源码 | `ad1dbba32db4b0204d2f769c762f329dc37c8895`；2026-11-06；workspace version `0.0.0` | 深入调用链依据。明确标为开发快照，没有构建并认证与稳定二进制的对应关系。[固定源码][C-snapshot] |
| 本机 Codex CLI | **0.167.0-alpha.4**；构建 commit 未独立验证 | 仅用于 help/status 和启动实验，不把实验现象倒推为上述源码的逐行执行结果。[实验记录](experiments.md) |
| Claude 最新公开发行 | **2.1.318**；tag `v2.1.318` → `646b74189c735abbccf78ef5cb7ddd38a07a36eb`；2026-11-04 发布 | GitHub latest 与 npm latest 一致；未核验原生安装器的独立 stable 更新通道。这个 commit 固定的是官方公开仓库材料，不代表完整运行时开源。[官方发布][D-r-release] |
| Claude 官方公开仓库 | 本地 checkout `90380efca7f9d73e206fac453f841b6acd664f4d` | 文档、示例、扩展与发布材料；未据仓库存在认定完整 Harness 可读。 |
| Claude 学习源码 | `jwuang/claude-code-sourcemap@a8a678cb6244e6770e1e421767ff0987a1d95549`，仓库声明 **2.1.88** | 用户指定的非官方 source map 还原快照；用于研究其可读设计，不认证官方原始仓库结构或当前发行行为。[仓库说明][R-readme] |
| 官方在线文档 | 2026-11-06 抓取 | 动态页面，按查询日使用；若页面标明最低版本，单独记录。不能倒推旧快照。[资料核验](official-docs.md) |

【实验观察】还原仓库中，tgz 内的 `cli.js.map` 与展开后的 map 字节一致；抽查 `main.tsx`、`query.ts`、`tools.ts` 与 map 的 `sourcesContent` 一致。官方 npm `2.1.88` 版本端点及 GitHub `v2.1.88` release 端点当日返回 404，故未完成官方来源核验，也没有验证整个还原树。**404 不证明该版本从未存在，更不能据此判定仓库造假。** [核验结果](evidence/sourcemap-provenance-check.json)

下文证据标记：**C**＝固定 Codex commit 源码证实；**R**＝固定第三方还原快照证实；**D**＝官方文档说明；**E**＝本次实际实验观察；**I**＝合理推断或迁移设计；**?**＝缺少证据。每项 C/R 链接固定到文件及行号。没有标签的示例、图和伪代码均为解释性抽象，不是假装真实运行轨迹。

CLI 客户端负责本地编排，不等于模型本身；模型权重、训练、服务端路由与隐藏推理不在源码可证范围。Codex 的本地 app server 也不等于 Codex 云端任务服务。IDE、桌面端仅在共享客户端接口、存储或能力开关的解释中出现。

## 2. 必要概念与整体架构图

### 六个边界

| 概念 | 职责 | 容易混淆但不同的对象 |
|---|---|---|
| Model | 输入上下文，生成文本或工具调用意图 | 不是文件权限控制器，也不是进程管理器 |
| Agent Loop | 请求、消费响应、执行工具、回填结果、判断继续的状态机 | 不是所有 Harness 功能的总称 |
| Harness | 包围 Loop 的配置、上下文、工具、权限、持久化、扩展和观察系统 | 不等于一段 system prompt |
| Tool | 带 schema、校验、执行和结果协议的能力接口 | 工具描述不等于授权；MCP 工具也不必在本地运行 |
| Session | 有身份、历史、配置及生命周期的一段交互 | 不等于某个 shell PID、PTY 或工具返回的 session_id |
| Memory | 为后续使用保留的信息及其读写机制 | 项目规范、transcript、压缩摘要、自动经验记忆是不同种类 |

这是便于复现的概念划分；两个项目具体模块名不完全相同。源码依据分别见 [Codex 状态与调用链](codex-loop-context.md)、[Claude 状态与调用链](claude-loop-context.md)。

### Codex CLI 架构

```mermaid
flowchart TB
    U[用户输入] --> UI[CLI TUI 或 exec]
    UI --> AS[本地 app server]
    AS --> S[Session / TurnContext / StepContext]
    CFG[配置层与模型目录] --> S
    INS[AGENTS 快照 / Skills / 扩展上下文] --> CTX[ContextManager 请求投影]
    S --> CTX
    STORE[本地 rollout JSONL / SQLite 元数据] <--> S
    MEM[门控的跨会话 memories] --> CTX
    CTX --> LOOP[run_turn / run_sampling_request]
    LOOP <--> MODEL[远端模型服务]
    LOOP --> ROUTER[ToolRouter / Registry / 并发门控]
    ROUTER --> POLICY[审批 / Hooks / 工具策略]
    POLICY --> EXEC[Shell / Patch / 执行环境沙箱]
    POLICY --> MCP[MCP binding / 外部服务]
    EXEC --> RESULT[结果 / 错误 / 进程句柄]
    MCP --> RESULT
    RESULT --> S
```

【C】TUI 与此快照的 `exec` 都通过本地 app-server 接入核心。图中 MCP 分支不代表受到 Shell 的同一 OS 沙箱保护。[C-entry]、[C-exec-entry]、[C-tools]、[C-policy]；细节见 [执行分稿](codex-execution.md)。

### Claude Code 架构

```mermaid
flowchart TB
    U[用户输入] --> UI[main / REPL 或 print QueryEngine]
    CFG[Settings / cwd / AppState] --> UI
    UI --> Q[query / queryLoop State]
    INS[CLAUDE.md / 条件规则 / 按需附件] --> CTX[上下文装配与 API 规范化]
    Q --> CTX
    MEM[Auto memory 索引与主题文件] --> CTX
    CTX <--> MODEL[模型 API / 提供商服务]
    MODEL --> CALL[tool_use]
    CALL --> EX[StreamingToolExecutor / toolExecution]
    EX --> P[Schema / Hooks / canUseTool]
    P --> TOOLS[Read / Edit / Grep / Bash / MCP / Agent]
    TOOLS --> R[tool_result / 输出文件 / 后台任务状态]
    R --> Q
    Q --> EVENTS[事件消费端]
    EVENTS --> LOG[JSONL transcript / 元数据]
    LOG --> UI
```

【R】这是还原快照的架构重建。`CLAUDE.md` 在该路径进入 meta user message，标签名 `system-reminder` 不会把它变成 API 的 system role。Bash 的沙箱只在相应执行分支启用。[R-entry]、[R-loop]、[R-context]、[R-exec]

### 每一层在解决什么问题

| 层 | 输入 → 输出 | 主控制者 | 状态在哪里 | 失败应如何显现 |
|---|---|---|---|---|
| 启动配置 | 参数、目录、配置文件 → 有效配置/模型 | 程序；用户与管理策略提供值 | 配置栈/AppState | 解析错误、禁用层、初始化失败 |
| 指令发现 | cwd/文件路径 → 带来源的规则文本 | 程序选文本；模型解释语义 | 指令缓存与上下文 | 跳过、告警、预算截断 |
| Agent Loop | 用户/工具事件 → 下一请求或结束 | 模型与程序分工 | Session/State | 有界错误、取消、停止原因 |
| Context | 历史/附件/预算 → 合法请求 | 程序装配，摘要可由模型生成 | 工作视图/压缩边界 | 协议修复、压缩重试或终止 |
| Memory/Session | 事件/经验 → 日志、索引、摘要 | 程序保存，部分内容由模型选 | JSONL、DB、文件 | 记录写失败；恢复信息可能不完整 |
| 工具执行 | 已校验 call → result/handle | 程序与 OS/外部服务 | 调用状态、进程表、输出文件 | 错误结果、超时、未知执行状态 |
| 权限隔离 | 意图/策略 → allow/ask/deny | 程序、用户、管理策略、OS | 审批上下文/沙箱配置 | 拒绝或受约束执行；自然语言不能直接授予权限 |
| 扩展 | 描述/配置/事件 → 指令、工具或 hook 结果 | 发现和触发由程序/模型分工 | 注册表、插件缓存、连接 | 加载/连接/执行错误 |
| 编排 | 子任务 → 子上下文、任务句柄、摘要 | 模型拆分；程序管理生命周期 | 子线程/任务表/transcript | 子任务失败、取消、清理 |
| 可靠性 | 失败/中断 → 重试、恢复或停止 | 程序规则与模型重新决策 | 重试计数、取消信号、日志 | 明确限制，不假装副作用已回滚 |
| 可观测性 | 事件/用量 → UI、JSONL、debug/telemetry | 程序；是否暴露受配置影响 | 日志文件/收集器 | 缺日志不能证明事件未发生 |

该表是共同分析框架；具体行为以以下两个源码章节为准，不表示两者所有分支等价。

## 3. Codex CLI 深入拆解

### 3.1 启动与指令：先确定运行条件，再生成规则快照

CLI 入口 `main → dispatch_cli` 选择 TUI/exec。当前快照的 `exec` 启动 in-process app-server，再通过 thread/start、turn/start 进入核心 `RegularTask → run_turn`。因此“app-server 初始化失败”可能发生在任何模型请求之前。【C：[C-entry]、[C-exec-entry]；本次 E 见第5节】

配置是**带来源的分层对象**。开发快照的 `ConfigLayerSource::precedence` 给 defaults、system/managed、user、profile、project、session flags 排序，且有兼容的 legacy managed 高优先级层；禁用层可以保留来源但不参与合并。当前官方文档对常见层的解释是 CLI → trusted 项目 → profile → user → system → defaults，组织 requirements 是额外约束。不能把“最后一个配置文件获胜”或“CLI 总能覆盖组织规则”当成通用规则。【C/D：[C-config]、[D-c-config]】

模型由配置和 `ModelsManager` 选定，恢复会话也会带回部分模型/指令状态。CLI 版本不等于模型版本；`cwd` 是会话和本轮环境的一部分，shell 内一次 `cd` 也不必改变宿主会话目录。【C：[C-model]；详见 [启动状态](codex-loop-context.md)】

`AGENTS.md` 的发现与自然语言含义应分开：

- 全局在 Codex home 选择首个非空 `AGENTS.override.md` 或 `AGENTS.md`。
- 项目自动发现从 project root 到选定 cwd；每层优先 `AGENTS.override.md`，再 `AGENTS.md`，再配置的 fallback。项目实现选择首个存在文件，不与全局非空检查混同。
- 文件按 root→cwd 拼接，共享字节预算；不是启动时递归读全仓库所有子目录。
- 开发快照的 `AgentsMdManager` 有快照刷新/缓存键及 context diff。文件发现、预算和变化注入由程序控制；冲突文本如何遵循仍是模型任务，不能当作确定性的 ACL 覆盖规则。【C：[C-agents]、[C-agent-read]、[C-agent-refresh]；D：[D-c-agents]】

迁移意义：让 `InstructionProvider` 返回 `{path, scope, content_hash, content}`，每次请求固定一次快照；不要把规则加载和文件授权写在同一个函数里。【I，依据上述职责分离】

### 3.2 Loop 的继续与结束不是模型一句话决定

核心状态包括 `Session`、跨轮 `SessionState`、单轮 `TurnContext`、单次采样 `StepContext`、历史投影 `ContextManager`。它们把“整段会话”“一次用户请求”“一次模型请求”区分开。【C：[C-state]、[C-loop]】

最小调用链：

```text
run_turn
  → run_sampling_request
  → history.for_prompt / build_prompt
  → ModelClientSession.stream
  → handle_output_item_done
  → ToolCallRuntime
  → record_annotated_conversation_items
  → 下一轮 / Stop hooks / 结束
```

源码里的关键条件是：

```rust
let needs_follow_up = model_needs_follow_up || has_pending_input;
```

【C：[run_turn:690][C-followup]】模型产生工具请求或 continuation 后继续；工具执行期间新来的用户/Agent 输入也能影响后续。没有 follow-up 时还要处理 Stop hook；有效 blocking feedback 可以让模型再做一轮。取消、fatal error 和预算条件由程序结束，出现一段 assistant 文本本身不等于任务结束。[C-loop]

“测试通过后才能完成”若只写在 AGENTS，是提示约束；若写成停止前检查且由程序读取测试结果，才是可验证的执行规则。两者可靠性来源不同。【I，依据 Loop 与 Hooks 分工】

### 3.3 上下文工程：四种优化不能混称 Memory

| 机制 | 实际处理 | 代价与失败边界 |
|---|---|---|
| 请求装配 | base instructions、world-state/项目规则、历史投影、工具 schemas、输出/模型参数 | 当前路径不自动发送整个仓库；文件通常经工具进入 |
| 输出裁剪 | 工具层缓冲/长度限制，再在 live history 按预算裁剪 | rollout 保存的是进入该层的原 payload，不能保证未经任何上游裁剪的 stdout |
| 窗口切换与压缩 | 按 token 状态选 TokenBudget reset（不生成摘要）、remote v2 或本地摘要等分支 | 摘要路径有损；远端算法不可从客户端证实；本地失败有限重试 |
| 缓存/增量传输 | `prompt_cache_key`、TTL、WebSocket previous_response_id/delta | 命中缓存时可减少重复计算；增量传输减少重复传输；不扩大 context window |

【C：请求 [C-prompt]、裁剪 [C-history] 与 [C-record]、压缩 [C-compact]、请求/缓存 [C-client]】

尤其值得复现的是请求合法性：

```rust
normalize::ensure_call_outputs_present(items);
normalize::remove_orphan_outputs(items);
```

【C：[history.rs:1177][C-pairing]】中断和压缩后，模型工具调用与结果仍须配对。这与“摘要读起来流畅”是两种不同的质量要求。

会话持久化采用 rollout JSONL 与 SQLite 元数据；resume 重建历史、usage 和部分 previous-turn 状态。跨会话 memories 又是另一条门控管道：选择 eligible rollout、抽取、consolidation，再给后续会话提供 recall。当前文档写本地 memories 默认关闭；不能写成 Codex 没有自动 memory，也不能说所有 CLI 默认都有。【C：[C-store]、[C-resume]、[C-memory]；D：[D-c-memory]】

### 3.4 Execution、权限、扩展与恢复

`ToolRouter` 决定本轮暴露的工具，`ToolRegistry`/handler 校验与分派，`ToolCallRuntime` 控制并发和取消。可并发工具取读锁，其他工具取写锁。这是程序调度，不是模型承诺不冲突。【C：[C-tools]、[C-registry]、[C-parallel]】

`exec_command` 返回输出、exit code，或仍在运行的 `session_id`；`write_stdin` 对该进程继续输入/取新输出。等待窗口 `yield_time_ms` 不等于杀进程超时，进程句柄不等于持久会话 ID。`apply_patch` 先 parse/verify，再执行；失败路径也可能报告已产生的 committed delta，因此不能用“报错”代替检查文件状态。【C：[C-exec]、[C-process]、[C-patch]】

`ToolOrchestrator` 把意图映射为 Forbidden、NeedsApproval 等策略，再选沙箱执行。只有符合条件的 sandbox denial 才能按审批策略申请扩大权限；不能把所有失败都当成自动无沙箱重试。`-a never` 是不请求交互审批，不是解除沙箱。【C：[C-policy]、[C-policy-retry]；D：[D-c-sandbox]】

扩展层次与状态：Skills 提供按需指令/资源；MCP 提供服务能力及 schema；Plugins 打包启用这些组件；Hooks 插入生命周期；计划工具产生可展示的计划状态，但不是自动证明计划已完成。子 Agent 有自己的线程/上下文与生命周期，分解任务仍由模型或用户决定。快照里的 `multi_agent` 默认 true，与默认 false 的 `MultiAgentV2` 是不同开关，不能把 V2 工具全集说成所有用户默认具备。【C：见 [执行研究的扩展与编排章节](codex-execution.md)，含固定源码导航 CE22–CE33；D：[D-c-subagents]】

可靠性边界：可回填工具错误与 fatal error 分开；取消可能终止等待/进程但不会自动回滚已经完成的副作用；PostToolUse 拒绝结果同样不能撤销动作。活动调用 ID reservation 只防部分路径中的重复活动调用，不是跨崩溃 exactly-once。JSONL、TUI 日志和 telemetry 可观察生命周期与用量，不能观察服务端隐藏推理或完整缓存实现。【C：见 [执行研究第7–8节](codex-execution.md)；?：没有本次故障注入数据证明更强保证】

## 4. Claude Code 深入拆解

本节 R 证据全部指仓库声明的 2.1.88 还原快照。动态官方文档的较新能力另标 D，不混入历史调用链。

### 4.1 启动、配置与目录规则

`main.main → run/preAction → init` 建立 CLI 状态，再进入交互 REPL 或 print/QueryEngine。bootstrap 区分 originalCwd、projectRoot 与可变 cwd；配置的标准来源按 user→project→local→flag→policy 合并，数组有去重合并逻辑，并非所有字段简单替换。实际启用来源还能由参数改变。模型选择受会话 override、环境配置、settings 与默认/allowlist 影响。【R：[R-entry]、[R-settings]、[R-model]；完整输入/输出及失败路径见 [启动分稿](claude-loop-context.md)】

`getMemoryFiles` 的名字容易误导：这里的一部分“memory”实际是人写的项目规范。它发现 managed/user 指令，再沿祖先目录加载 `CLAUDE.md`、`.claude/CLAUDE.md`、无条件 rules 和 local 文件；`@path` 导入有深度、去重和信任检查。文件相关工具触发 `getNestedMemoryAttachmentsForFile` 后，可继续附加子目录与条件规则。【R：[R-instructions]、[R-nested]】

这些内容拼成 `Contents of <path>...`，再通过 `prependUserContext` 进入带 `<system-reminder>` 标签的 meta user message。程序选择和组织规则，但没有把矛盾自然语言解析为确定性的“子字段覆盖父字段”。【R：[R-context]】

**版本变化必须保留：**当前官方文档支持直接使用 `AGENTS.md`，明确要求 **v2.1.277+**；默认 fallback 还取决于 cwd/祖先是否存在项目 CLAUDE 指令。这个能力不能倒推到 2.1.88。当前文档所述 interactive 起始 auto 权限模式涉及 **v2.1.283+**，也不能替代旧快照的默认设置。【D：[D-r-memory]、[D-r-works]】

### 4.2 显式 State 推进，生成器对外输出事件

`query()` 是 async generator，内部 `queryLoop()` 管理显式 `State`：messages、ToolUseContext、压缩追踪、恢复次数、Stop Hook 状态和 turnCount。REPL/QueryEngine 消费事件并维护显示与持久化。I/O 依赖通过 `productionDeps()` 注入，这使替换 fake model 测控制流成为可行的工程设计。【R：[R-loop]、[R-deps]】

模型流里实际出现 `tool_use` 会置续跑条件，代码明确不只依赖 `stop_reason`。工具结果合并成下一状态：

```ts
const next: State = {
  messages: [...messagesForQuery, ...assistantMessages, ...toolResults],
  toolUseContext: toolUseContextWithQueryTracking,
  // 省略计数、压缩和恢复字段
  transition: { reason: 'next_turn' },
}
state = next
```

【R，省略式源码片段：[query.ts:1715][R-next]】无工具调用时仍可有 Stop hook 反馈；maxTurns、abort、上下文硬限制和输出恢复上限属于程序规则。API 错误不会无限经 Stop hook 再请求，避免错误循环。【R：[R-followup]、[R-stop]】

设计取舍：显式 State 和事件流方便 UI、无头 CLI、子 Agent 共用核心，也增加状态一致性、取消传播与事件消费端持久化的维护成本。这是结构上的推断，不是性能基准。【I，依据 R-loop/R-deps】

### 4.3 上下文、缓存与压缩

每次逻辑请求包含 system prompt/systemContext、userContext、选定历史与附件、工具 schema、模型/输出参数。启动 git status 是缓存快照，不能当成修改后的实时仓库状态。API 层规范化 messages，并修复 tool_use/tool_result 配对；恢复或摘要不能破坏协议。【R：[R-request]、[R-api]】

四个层次值得区分：

1. **大输出落盘与引用。** `persistToolResult` 将过长文本保存到会话 tool-results，回填 preview/path。`ContentReplacementState` 保存稳定的旧结果替换，避免每轮重写历史前缀。保存失败走 fallback，不假装文件已存在。【R：[R-output]】
2. **microcompaction。** 可以清理旧工具输出；某些 cached 路径受编译 feature、模型与 main-thread 条件限制，不能写成所有用户默认行为。【R：[R-micro]】
3. **autocompact。** 该快照按照模型窗口、输出预留和安全余量判断；并非通用固定“剩10%”。连续失败三次会熔断，避免无限花费；成功重置失败计数。【R：[R-auto]】
4. **重建工作集。** 压缩后不只是 summary，还包含 boundary、保留消息、attachments 和 hookResults；清理读文件缓存后可重新补近期文件、计划、已使用技能和异步任务状态。【R：[R-compact]】

```ts
return [result.boundaryMarker, ...result.summaryMessages,
        ...(result.messagesToKeep ?? []),
        ...result.attachments, ...result.hookResults]
```

【R，源码短片段：[compact.ts][R-compact]】设计上，这把语义摘要和确定性的运行状态恢复分开。它减少“摘要提到文件，但工作集中已经没有对应事实”的风险；是否优于其他压缩策略仍需受控实验。【I】

`cache_control` 与 cache breakpoint 是计算/费用优化；能确认客户端如何标记请求，不能确认服务端完整 KV cache 或路由。保持旧前缀稳定有助于缓存复用，但缓存不会让已移出请求的内容自动变成可召回记忆。【R：[R-cache]；I：后半句为协议边界解释】

### 4.4 Session、auto memory 与恢复

JSONL transcript 保存消息链与相关事件，UUID/parentUuid 支持去重和链路；压缩 boundary 可以改变恢复时的活动历史，而不是必须物理删除旧行。写队列与 cleanup flush 也意味着“消息进入内存”和“已经持久化”不是完全相同的时点。【R：[R-session]】

`processResumedConversation` 恢复 session ID、消息、成本、元数据及工作树位置，并把文件历史快照交给后续恢复路径；fork 使用新 ID。记录层 UUID 去重不等于 Shell 副作用幂等。没有证据说明 transcript 能复活原 PID、JS Promise 或所有 MCP 连接。【R：[R-resume]；I：进程恢复边界】

该快照正常本地运行路径中的 `isAutoMemoryEnabled()` 默认返回 true，但可被环境、bare/simple、settings 和远端持久化条件覆盖。核心是 `MEMORY.md` 索引和主题文件：程序控制目录/入口预算，提示引导模型通过文件工具维护有用经验。还有独立门控的后台抽取分支，不能当成人人都默认使用。入口的 200 行/25000 限制在此实现用 JS `string.length`，不能精确称为 25000 UTF-8 字节。【R：[R-memory]、[R-memory-path]】

迁移时先做可审阅、可删除的显式 memory 文件；不要把每次会话自动转成永久“事实”。测试、依赖版本和目录状态会过时，需要时间、来源及重新验证规则。【I，依据上述读写分工】

### 4.5 工具、权限、扩展和子 Agent

真正的执行入口是：

```text
getAllBaseTools → runToolUse → checkPermissionsAndCallTool
  → schema 与 validateInput
  → PreToolUse → resolveHookPermissionDecision / canUseTool
  → tool.call → PostToolUse 或 Failure → tool_result
```

【R：[R-tools]、[R-exec]】schema 错误、拒绝与工具异常可返回相关 call ID 的错误结果。模型可以据此改计划，但 Harness 不保证模型一定正确修复。

`StreamingToolExecutor` 根据 `isConcurrencySafe(input)` 执行并发安全调用，非并发操作构成屏障。MCP 的 readOnlyHint 来自服务器，不能当作无副作用证明。Bash 错误可取消同组兄弟工具而不直接终止父 query；用户取消审批又有不同的取消传播规则。【R：[R-parallel]】

`FileEditTool` 在验证阶段要求先读且内容未过期，执行前再检查磁盘，降低用户/linter 同时修改造成的覆盖；这是乐观并发保护，不是跨进程文件事务。Bash 走 `exec → sandbox wrapper → spawn`，可返回后台任务句柄；Grep 是结构化搜索工具，均有各自输入与输出合同。【R：[R-edit]、[R-shell]；详见 [执行分稿](claude-execution.md)】

权限程序检查显式 deny/ask、工具专属命令/路径限制及敏感路径；不能由模型解释、hook allow 或“bypass”名称就推导一切允许。审批决定意图能否发起，shell sandbox 限制命令及子进程能力。Hooks、文件工具和 MCP 不自动在该 shell sandbox 内。【R：[R-policy]、[R-shell]；D：[D-r-sandbox]】

Skills/commands 扩展提示或命令入口，MCP 扩展工具，plugins 打包这些组件，hooks 在程序事件点运行。`AgentTool → runAgent → query` 复用核心 loop，但分配 agentId、工具集、取消控制、独立历史和 sidechain transcript。后台 TaskState 有 pending/running/completed/failed/killed 等状态，转后台可以在原任务上改状态，不必重启命令。内部 coordinator/KAIROS 或 feature 文件存在不是普通账户能力证据。【R：[R-subagent]、[R-task]；扩展发现、hook超时与清理证据见 [执行分稿第4–6节](claude-execution.md)】

可观测资料包括 transcript、任务输出、debug 日志和部分用量/权限事件；debug 不一定默认持续写入。完整 API 请求、真实服务端缓存、模型私有推理及内部遥测不保证对用户可见。【R：执行分稿第6节；D：[D-r-works]】

## 5. 同一任务的执行链路与实验结果

### 5.1 相同仓库、固定任务与实际结果

两个独立合成 Git 仓库的函数和测试完全相同，分别放置根目录及 `src/` 的 AGENTS/CLAUDE 指令。任务是修复分块函数、添加边界测试、运行 unittest 并解释修改。[输入](experiments/task.txt)、[仓库与结果](experiments.md)

初始缺陷：

```python
def chunked(items, size):
    return [items[index:index + size]
            for index in range(0, len(items) - 1, size)]
```

`[1,2,3,4,5]` 按 2 分块会丢失最后的 `[5]`。参考修复是拒绝 `size <= 0`，循环边界改为 `len(items)`；空输入自然返回 `[]`。参考补丁由研究脚本单独生成，未交给 Agent 当答案。

| 实际执行项 | 结果 | 能支持什么结论 |
|---|---|---|
| Linux 云环境预检 | Python 3.12.14；不是 WSL2 实测 | 仅固定本次环境 |
| Codex version/status | 0.167.0-alpha.4；Logged in using ChatGPT | 有 CLI 与登录状态，不证明完整运行条件就绪 |
| Codex 唯一小任务 | 0.21秒退出1；in-process app-server 初始化遇到 `Read-only file system (os error 30)`；JSONL为空 | **实际尝试启动，但没有模型/工具 trace；不能定位具体失败文件** |
| Claude CLI 检查 | PATH 无 `claude` | 未启动官方 CLI，也未运行第三方还原包 |
| 初始测试 | 2项，1项失败 | 缺陷可复现 |
| 独立参考修复 | 6项全部通过 | 夹具与参考修改有效，**不是产品自动任务成功** |
| 实验后状态 | 两个产品用的仓库工作树均干净 | 失败启动未留下可见修改 |

【E：[预检](experiments/preflight.json)、[运行命令](experiments/codex-run.json)、[启动错误](experiments/logs/codex-task.stderr.txt)、[初始测试](experiments/logs/baseline.stderr.txt)、[参考测试](experiments/logs/reference.stderr.txt)】

### 5.2 Codex 完整链路重建

下面是 **C 源码支持的概念时序，不是本次运行 trace**。假定模型选择“读文件→修改→测试”，它具体采用哪些工具、是否先运行失败测试，仍是待实测行为。

```mermaid
sequenceDiagram
    participant U as 用户
    participant CLI as CLI / 本地 app server
    participant S as Session / ContextManager
    participant M as 远端模型
    participant T as Tool runtime
    participant P as 审批与沙箱
    participant F as 文件 / 测试进程
    participant L as Rollout / 元数据
    U->>CLI: 修复 chunked 并测试
    CLI->>S: 配置 / cwd / AGENTS / 新建或恢复线程
    S->>L: 记录输入与会话事件
    loop 需要 follow-up 或新输入
        S->>S: 指令快照 / 历史投影 / 配对 / 预算
        S->>M: instructions + input + tool specs
        M-->>T: 工具调用与 call_id
        T->>T: 校验 / 并发门控 / PreToolUse
        T->>P: 请求授权和执行边界
        alt 允许
            P->>F: 读取 / 应用补丁 / 运行 unittest
            F-->>T: 内容 / diff / exit code
        else 拒绝或错误
            P-->>T: denied / error
        end
        T-->>S: 与 call_id 配对的结果
        S->>L: 原始事件；另更新有预算的工作视图
    end
    S->>S: Stop hooks / 停止条件
    S-->>CLI: 完成或失败事件
    CLI-->>U: 修改与实际测试结果说明
```

关键函数：`run_turn → run_sampling_request → build_prompt → ModelClientSession.stream → handle_output_item_done → ToolCallRuntime → record_annotated_conversation_items`。工具call在执行前入账，中断时有对应结果处理。状态结构见第3节；固定源码入口见 [C-loop]、[C-prompt]、[C-record]、[C-policy]、[call分派与先记录](https://github.com/openai/codex/blob/ad1dbba32db4b0204d2f769c762f329dc37c8895/codex-rs/core/src/stream_events_utils.rs#L350-L404)。

```python
# 概念抽象；不是原项目函数，也没有省略路径的安全保证。
session = start_or_replay_thread(config)
record_user_input(session, task)
while not cancelled:
    step = snapshot_config_instructions_tools_environment(session)
    request = project_normalize_and_budget(session.events, step)
    response = await stream_model(request)
    record_model_items_before_dispatch(session, response)  # 包括文本和call
    for call in response.tool_calls:
        result = await validate_approve_execute(call, step)
        record_original_result_and_prompt_view(session, call.id, result)
        # 中断路径也要为已入账call记录明确的aborted/unknown结果。
    new_inputs = drain_pending_input()
    record_inputs(session, new_inputs)
    if response.needs_follow_up or new_inputs:
        compact_or_rollover_if_needed(session)
        continue
    feedback = await stop_hooks(response)
    if feedback.requires_continuation and feedback.messages:
        record_inputs(session, feedback.messages)
        continue
    break
# 生命周期处理负责持久化/收尾；这里不是逐行 run_turn 翻译。
```

### 5.3 Claude Code 完整链路重建

下面是 **R 还原源码支持的概念时序**，既不是官方当前版调用栈，也不是实际完成修复的记录。

```mermaid
sequenceDiagram
    participant U as 用户
    participant UI as REPL / QueryEngine
    participant Q as queryLoop
    participant M as 模型 API
    participant X as Tool Executor
    participant P as Hooks / canUseTool
    participant F as Read / Edit / Bash
    participant L as Transcript / 输出文件
    U->>UI: 修复 chunked 并测试
    UI->>Q: messages / systemPrompt / userContext / ToolUseContext
    loop 仍有 tool_use 或 Stop hook 反馈
        Q->>Q: 大输出处理 / 预算 / 必要时压缩 / 规范化
        Q->>M: model + system + messages + tools
        M-->>Q: text / tool_use
        Q->>X: schema与参数 / 调用ID
        X->>P: PreToolUse + 权限决策
        alt 允许
            P->>F: 执行调用
            F->>F: Edit前重查文件；Bash按配置沙箱执行
            F-->>X: 结果 / exit code / 任务句柄
        else 拒绝或失败
            P-->>X: deny / error
        end
        X-->>Q: tool_result
        Q->>Q: 推进 State.messages
        Q-->>UI: 流式事件
        UI->>L: 消费端记录消息与元数据
    end
    UI-->>U: 结束说明
```

关键函数：`main → REPL/QueryEngine → query → queryLoop → deps.callModel/queryModelWithStreaming → runToolUse → checkPermissionsAndCallTool → tool.call`，回填后推进 `State`，日志由消费端记录。[R-entry]、[R-loop]、[R-api]、[R-exec]、[R-session]

```python
# 概念抽象；真实实现还支持流式并发工具执行。
state = load_or_create_session()
while within_budget() and not aborted():
    view = build_context(state.messages, instructions, attachments)
    view = compact_and_rebuild_if_needed(view)
    response = await call_model(normalize_and_pair(view), exposed_tools)
    calls = actual_tool_use_blocks(response)
    emit_events_for_persistence(response)
    if calls:
        results = await execute_with_hooks_and_permissions(calls)
        state.messages = view.messages + response.messages + results
        emit_events_for_persistence(results)
        continue
    if response.is_api_error:
        break  # 错误另行处理，不经普通Stop Hook反复续跑
    feedback = await stop_hooks(response)
    if feedback.requires_continuation:
        state.messages = view.messages + response.messages + feedback.messages
        emit_events_for_persistence(feedback.messages)
        continue
    break
```

### 5.4 六组检验与可复制步骤

所有步骤、输入、预算与结果模板已写入 [RUNBOOK](experiments/RUNBOOK.md)。当前六组行为实验均 **未执行**；已执行的启动失败不冒充权限拒绝实验。

| 实验 | 假设与步骤 | 预期与解释边界 | 本次结果 |
|---|---|---|---|
| 根/子目录指令 | 根与子目录放不同标记；分别从根/子目录启动；再对照访问子目录文件 | 检查不同发现算法；模型没输出标记不证明没加载 | 未执行；规则夹具已准备 |
| 工具报错重试 | `flaky_once.py` 首次退出7、其次0；要求最多重试一次 | 对比 call_id/计数，区分执行器重试与模型新请求 | 未执行；生成器已提供 |
| 大输出与长会话 | 约0.5MiB，头中尾 sentinel；长会话压缩另作对照 | 一次大输出不等于上下文满；漏答也可能是模型忽略 | 未执行；生成器已提供 |
| 会话恢复 | 保留session ID，退出后问实验代号；另测后台PID | 分别核验历史恢复与进程接管，不由“记住代号”推出完整恢复 | 未执行；命令已核准/注明来源 |
| 权限拒绝/中断 | 只读或禁止编辑工具；运行受控sleep再取消 | 外部核验文件/PID；无工具请求不能证明执行时拦截；两者权限面不等价 | 未执行；启动错误不算此实验 |
| 扩展机制 | 创建显式调用的 `lab-audit` Skill，做有/无对照 | 技能改变指令而非授权；仅输出标记不足以证明内部加载过程 | 未执行；两种布局均提供 |

【I，实验设计】每次记录 CLI、模型 ID、effort、系统、权限、指令/配置 hash、冷/热缓存、完整输入、工具事件、退出码和外部验证。重复多次并固定条件；模型不同、文件系统不同、工具目录不同都可能改变结果。一次任务成败不足以排名 Harness，也无法量化两者 token 成本优劣。

## 6. 有证据支持的对照表

### 6.1 控制、状态与取舍

| 维度 | Codex 开发快照 | Claude 还原快照 / 当前文档 | 迁移时应保留的区别 |
|---|---|---|---|
| 主循环 | Session/Turn/Step 分层，follow-up与pending input共同驱动 [C-loop] | 显式State + async generator，实际tool_use驱动 [R-loop] | 不用assistant文本非空判断任务完成 |
| 指令 | root→cwd AGENTS发现、预算、快照diff [C-agents] | CLAUDE祖先加载+文件相关嵌套附件 [R-instructions]、[R-nested] | 两者自动发现时机不同；文本指导不是ACL |
| 输出成本 | 工具层限制+history截断，rollout另存 [C-history] | 大输出落盘+稳定引用替换 [R-output] | 原始证据与请求预算各自设计 |
| 压缩 | 多分支，含远端不透明路径 [C-compact] | summary+边界+附件重建，失败熔断 [R-auto]、[R-compact] | 先做一种可测试策略，不照搬所有分支 |
| 缓存 | cache key/TTL、WebSocket增量 [C-client] | cache_control/断点、稳定前缀 [R-cache] | 缓存命中时可减少重复计算；不替代记忆或提高窗口容量 |
| 持久化 | JSONL rollout + SQLite元数据 [C-store] | JSONL UUID/parent链、元数据 [R-session] | 记录去重≠副作用幂等 |
| 跨会话记忆 | 门控抽取与consolidation；当前默认关 [C-memory]、[D-c-memory] | 索引/主题文件；正常本地路径默认true，受设置覆盖，另有门控后台路径 [R-memory] | 资格、清理、来源、错误纠正比“存更多”重要 |
| 并发工具 | runtime并发标记+读写锁 [C-parallel] | isConcurrencySafe+执行队列屏障 [R-parallel] | 读并发、写有序先于盲目并行 |
| 编辑 | patch解析、验证、策略后执行 [C-patch] | readFileState+二次过期检查 [R-edit] | 两者接口不同；可借鉴expected hash而不强求API同名 |
| 审批/隔离 | ToolOrchestrator与OS/环境沙箱分层 [C-policy] | canUseTool与shell sandbox分层 [R-policy]、[D-r-sandbox] | 工具调用合法不代表所有外部能力受隔离 |
| 扩展 | Skills/MCP/Plugins/Hooks，受配置与模型目录影响 | Skills/commands/MCP/plugins/hooks，受feature和配置影响 | 名字相似不意味着事件、权限、参数等价；见两份执行分稿 |
| 子Agent | 独立线程/上下文及父子生命周期；V1/V2有门控区别 | 独立上下文+sidechain transcript，复用query [R-subagent] | 上下文隔离不自动解决共享文件冲突 |
| 调试 | exec JSONL、日志/telemetry及usage | transcript、debug、task output及usage | 可观察事件≠所有原始请求与服务端内部 |
| 维护成本 | Rust模块/本地协议/多平台执行层较多 | TypeScript状态流/事件消费/工具和hook分支较多 | 复杂度来源不同；本研究没有工程工时或性能基准，不能排序 |

### 6.2 Windows 11 与 WSL2 必须分开

| 环境 | Codex 当前官方说明 | Claude 当前官方说明 |
|---|---|---|
| Windows 11 原生 | 有原生Windows sandbox；推荐elevated，unelevated是较弱fallback | 可运行CLI；**不支持shell sandbox** |
| WSL2 Linux进程 | Linux sandbox路径，当前使用bubblewrap/seccomp | shell sandbox依赖bubblewrap+socat；部分Unix socket阻断还涉及optional seccomp |
| WSL1 | 当前bwrap实现不支持，文档指0.115起发生变化 | 不支持shell sandbox |
| 覆盖范围 | 按工具/执行环境逐类判断，不能外推远端MCP | shell sandbox不包括Read/Edit/Write、MCP服务和hooks |

【D：[Codex Windows][D-c-win]、[Codex sandbox][D-c-sandbox]、[Claude sandbox][D-r-sandbox]、[Claude setup][D-r-setup]】本次没有任何 Windows/WSL2 实测。WSL2 也不是自动完整隔离：Windows互操作、挂载路径和Unix sockets会改变边界。学习实验建议先把仓库与工具链放在WSL2 Linux文件系统，随后单独验证原生Windows；这是控制变量建议，不是产品性能结论。

## 7. Mini Coding Agent 最小复现路线

以下均为 **I：基于上述机制的设计建议**，不是两个产品的现成API。本阶段目标是在一个受信任小仓库可靠完成“读→改→测→解释”，并能说明每一步为何发生、执行是否成功、什么内容进入了请求。

### 7.1 五个最值得复现的机制

| 机制及来源 | 解决的具体问题 | 最小实现与接口 | 推荐语言及原因 | 验证实验 | 局限与先不实现的部分 |
|---|---|---|---|---|---|
| 有类型的工具执行与状态机 [C-tools]、[R-exec] | 模型返回非法参数、工具报错或没有可靠结束条件 | `ToolSpec`、`ToolCall`、`ToolResult`；read/search/edit/run_tests四种能力；schema→policy→execute→result；严格call_id配对 | **Python**：Pydantic、asyncio和subprocess适合你的后端经验；若重点是浏览器流式UI，可用TS/Zod/AbortController | 用fake model依次给未知工具、坏参数、失败测试、修正调用，断言每步只有允许动作执行且有明确结果 | 不先支持任意shell字符串、代码执行沙箱平台或复杂插件市场 |
| 有来源的项目指令快照 [C-agents]、[R-instructions] | 规则混乱、子目录不相关规则污染上下文 | `resolve(root,cwd,target?) -> Instruction[]`，字段path/scope/hash/content；先只支持root→cwd，清楚定义冲突提示 | **Python**：pathlib和类型模型足够；TS同样可行，语言不影响规则语义 | 合成父子目录/override/空文件/超预算，直接断言加载列表与顺序，再测模型遵循 | 指令不当权限；按文件懒加载第二阶段再加；不复制企业策略层 |
| 追加事件日志与恢复 [C-store]、[R-session] | 进程退出后不知道做过什么；重复执行副作用 | `append(Event)`、`replay(session_id)`；JSONL带seq/id/time/type；快照是可重建投影；工具状态planned/running/succeeded/failed/unknown | **Python**：标准库先实现；后期SQLite支持查询/事务，比先引入数据库服务更小 | 在“动作已发生、结果未落盘”处注入崩溃；恢复应标unknown并检查实际文件，不盲目重跑 | 追加/fsync只改善持久性，不保证外部exactly-once；不恢复任意PID |
| 权限与编辑防过期 [C-policy]、[R-policy]、[R-edit] | 模型越界写文件、审批后文件变动、shell间接绕过 | `authorize(intent)->allow/ask/deny`；工具先把参数变成文件/命令意图；Edit带expected_hash；写前复核；命令按argv/固定test profile运行 | **Python**：易用subprocess(argv,shell=False)及hashlib；OS隔离用平台工具另层实现 | 越界路径、symlink、用户修改后Edit、测试超时；核验拒绝时无目标修改，取消后无遗留进程 | path检查与shell=False都不是完整沙箱；受信任练习先限工具；不做AI审批分类器 |
| 工作上下文投影与有预算压缩 [C-history]、[R-output]、[R-compact] | 大日志挤出任务目标、摘要丢状态、恢复后协议破坏 | `project(events,budget)->Request`；输出存artifact+preview/hash；固定保留目标/规则/近期call-result；摘要checkpoint包含任务、决策、变更文件、未决错误、证据引用 | **Python**：便于本地脚本、测试和token统计；TypeScript适合直接接流式客户端，两者均需provider adapter | 0.5MiB日志+多轮fake模型；断言请求预算、配对、可取回原文；压缩后重跑同一验收任务 | token估计需留余量；摘要有损，不能保证语义无损；先不做远程compaction或向量检索 |

自动 memory、子 Agent 与扩展不必在第一版齐全。先让项目指令和session复用提供基本连续性，再增加**人工可审阅的经验文件**；先证明单 Agent 的事件/权限/取消正确，再考虑多 Agent。这个顺序来自状态和副作用边界，不是对功能重要性的绝对排序。

### 7.2 最小模块架构

```mermaid
flowchart TB
    CLI[CLI 输入与展示] --> Runner[AgentRunner 状态机]
    Config[ConfigResolver] --> Runner
    IP[InstructionProvider] --> CP[ContextProjector]
    Store[SessionStore 事件日志] <--> Runner
    Store --> CP
    Art[ArtifactStore 原始工具结果] <--> CP
    CP --> MA[ModelAdapter]
    MA --> Runner
    Runner --> TR[ToolRegistry 与参数校验]
    TR --> PE[PolicyEngine]
    PE --> EX[Executor 文件工具与测试进程]
    EX --> Art
    EX --> Runner
    Runner --> OBS[事件轨迹 / 用量 / 停止原因]
```

关键接口可以先保持如下规模：

```python
@dataclass(frozen=True)
class ToolCall:
    id: str
    name: str
    arguments: dict

@dataclass(frozen=True)
class ToolResult:
    call_id: str
    status: str       # succeeded / failed / denied / cancelled / unknown
    summary: str
    artifact_id: str | None
    exit_code: int | None

class ModelAdapter(Protocol):
    async def complete(self, request: ModelRequest) -> ModelResponse: ...

class ContextProjector(Protocol):
    def project(self, events, instruction_snapshot, budget) -> ModelRequest: ...

class PolicyEngine(Protocol):
    def authorize(self, intent: ExecutionIntent, policy) -> Decision: ...

class SessionStore(Protocol):
    def append(self, event: Event) -> None: ...
    def replay(self, session_id: str) -> SessionState: ...

class Executor(Protocol):
    async def execute(self, approved_intent, cancellation) -> ToolResult: ...
```

这是接口草图，不是可直接运行程序；其余类型需由项目定义。重要边界是：`ModelAdapter` 不直接操作文件；`ContextProjector` 不修改历史事实；`PolicyEngine` 不依赖模型的“我已获批准”文字；`Executor` 报告实际退出状态；`SessionStore` 不把恢复等同于重执行。

建议事件序列：

```text
UserInputRecorded
InstructionSnapshotCreated
ModelRequestStarted / ModelResponseReceived
ToolCallProposed
ToolCallValidated / ToolCallRejected
PermissionAllowed / PermissionDenied
ToolExecutionStarted
ToolExecutionFinished / ToolExecutionUnknown
ContextCheckpointCreated
TurnCompleted / TurnInterrupted / TurnFailed
```

对副作用工具，在实际执行前写入 started 事件；崩溃恢复时无 finished 的调用转为 unknown。对于文件修改，比较预期hash、实际hash和补丁可帮助判断；对远端服务，需要它自己的幂等键或查询API。不能只凭本地日志补一个“成功”来消除不确定性。

### 7.3 分阶段实施与验收

| 阶段 | 做什么 | 完成标准 |
|---|---|---|
| 0 确定性骨架 | fake ModelAdapter、四个工具、结构化错误、基本目录限制、硬性轮数/时间/输出预算 | 不调用真实模型也能走完读→改→测；非法调用不执行；所有call有结果或明确unknown |
| 1 项目指令 | root→cwd发现、来源hash、预算、请求中可检查的指令段 | 文件发现单测确定；模型行为测试与文件发现测试分开报告 |
| 2 会话持久化 | append日志、重建State、显式resume/fork；保存输出artifact | 中途退出仍能解释已做/未做；崩溃副作用不被盲目重放 |
| 3 完整权限与取消 | allow/ask/deny、expected hash编辑、进程组取消、实际OS隔离适配 | 拒绝时无副作用；文件并发修改被发现；超时不遗留子进程；平台差异有测试 |
| 4 上下文预算 | 输出引用、协议配对、近期窗口、一次摘要checkpoint和重建 | 请求不超预算；保留验收条件与未决错误；原始日志可取回；摘要失败保留旧checkpoint |
| 5 小规模真实模型 | 同一chunked任务、多次重复、记录模型/配置/token/trace | 外部测试验证修改；失败能定位模型选择、工具、权限、上下文或环境层 |
| 6 可选增强 | 一种Skill、一个PreToolUse hook、显式memory；随后才做只读子Agent | 每新增能力都有独立可观察事件、权限边界和回归实验 |

阶段0就有基本安全边界，阶段3是补完整策略与OS层，不能先上线任意执行再“以后加安全”。自动写memory、插件热更新、复杂plan mode、跨机器任务恢复、prompt cache优化都可以推迟。

对你的背景，建议先用 **Python + asyncio + Pydantic + JSONL/SQLite** 做核心。若以后需要浏览器UI，再让JS前端订阅事件流。选择TypeScript也完全可行，特别是希望沿Claude还原源码练习Zod、AsyncGenerator和AbortController时；不需要为了同时学习两套产品就维护两种语言的Harness。

## 8. 源码阅读导航、来源清单和未知项

### 8.1 阅读顺序

不要从数千行入口逐行通读。先画出状态与数据，再追一个call_id：

| 顺序 | Codex 固定源码入口 | Claude 固定还原源码入口 | 阅读目标 |
|---|---|---|---|
| 1 | `cli/src/main.rs::dispatch_cli` [C-entry]；`exec/src/lib.rs` [C-exec-entry] | `src/main.tsx` [R-entry]；REPL/QueryEngine见分稿 | 找UI/本地服务/核心边界 |
| 2 | `core/src/session/turn.rs::run_turn` [C-loop] | `src/query.ts::queryLoop` [R-loop] | 找继续、等待、取消、停止与状态推进 |
| 3 | `context_manager/history.rs` [C-history]；`build_prompt` [C-prompt] | `services/api/claude.ts` [R-api]；`context.ts`/api userContext [R-context] | 列出实际请求字段和来源 |
| 4 | `tools/router.rs`、`registry.rs`、`orchestrator.rs` [C-tools]、[C-registry]、[C-policy] | `services/tools/toolExecution.ts`、`permissions.ts` [R-exec]、[R-policy] | 追模型意图如何变成执行权 |
| 5 | unified_exec/apply_patch [C-exec]、[C-patch] | FileEdit/Bash [R-edit]、[R-shell] | 读一个工具的完整合同与失败路径 |
| 6 | `agents_md.rs`、`agents_md_manager.rs` [C-agents]、[C-agent-refresh] | `utils/claudemd.ts`、`attachments.ts` [R-instructions]、[R-nested] | 验证目录规则而非凭经验推断 |
| 7 | `compact.rs`、thread-store、memories [C-compact]、[C-store]、[C-memory] | compact、sessionStorage、memdir [R-compact]、[R-session]、[R-memory] | 区分上下文、持久记录与跨会话经验 |

### 8.2 已保存的研究材料

- [Codex 循环与上下文细读](codex-loop-context.md)：配置优先级、真实入口衔接、指令快照、上下文与memory管道。
- [Codex 执行与扩展细读](codex-execution.md)：43个固定源码导航，工具、审批、沙箱、后台进程、hooks、子Agent与日志。
- [Claude 循环与上下文细读](claude-loop-context.md)：State、指令角色、API构造、压缩、resume和memory。
- [Claude 执行与扩展细读](claude-execution.md)：工具接口、权限调用链、防过期编辑、输出保存、任务与清理。
- [官方文档核验](official-docs.md)：当日动态文档与版本差异；`official-docs-raw-*.txt` 是抽取记录，部分受字符上限截断，不是完整网站镜像。
- [实验报告](experiments.md)、[复现步骤](experiments/RUNBOOK.md)、[统一输入](experiments/task.txt)、[参考补丁](experiments/reference.patch)。
- [版本清单](evidence/versions.json)、[source map内部一致性检查](evidence/sourcemap-provenance-check.json)，以及 `evidence/` 下GitHub/npm实际查询结果。

主报告中的固定源码链接属于研究快照；官方文档链接属于查询日契约。报告文件和原始材料均保存在 `/workspace/harness-lab/comparison/`，上游源码仓库未改动。

### 8.3 明确未知，以及补齐证据的方法

| 未知项 | 缺少什么 | 怎样进一步核验 |
|---|---|---|
| Codex开发快照、稳定发行与本机alpha逐行对应 | 固定tag diff、可复现构建/二进制来源 | 另建稳定tag checkout并比较关键路径；记录构建产物 |
| Claude还原树是否完整对应官方2.1.88 | 可认证的历史官方包、完整逐文件映射、构建条件 | 若以后获得可靠发行物，核对integrity与全部sourcesContent；当前不由404猜结论 |
| Claude当前2.1.318内部实现 | 完整可读源码或官方稳定内部接口说明 | 用当前官方CLI做可观察实验，继续把实现保留未知 |
| feature、账户rollout与实际模型目录 | 账户运行配置、服务响应和实际工具目录 | 每次实验保存工具暴露面与有效设置；不从文件存在推默认可用 |
| 服务端缓存、远程compaction、隐藏提示处理 | 服务实现或权威契约 | 只报告客户端请求与usage；不编造服务端算法 |
| 各自真实token/延迟/任务成功率 | 同条件多次运行样本 | 固定任务、模型、配置、缓存冷热并重复；不要用本次启动失败排名 |
| 六组行为实验的实际结果 | 可写状态目录的Codex运行环境；官方Claude CLI与认证 | 按RUNBOOK执行，保留原始trace及外部文件/PID核验 |
| Windows/WSL2实际隔离效果 | 两个平台的安装、backend配置与运行测试 | 单独记录原生Windows和WSL2，检查挂载/互操作/网络边界 |
| 跨崩溃工具exactly-once | 持久幂等协议及故障注入验证 | 故障点注入、外部状态查询、明确unknown，而非自动重放 |

这份研究可直接用于实现模块边界、选择测试点和阅读源码；没有把产品宣传、模型自述、社区猜测或私有推理过程当作实现证据。

## 9. Pi 与 DeepSeek Harness 带来的两种实现选择

Pi 把通用模型循环、编码会话和模型适配器分成三个包。DSH 把这几项职责连同工具注册表和持久化后端装配为 Cordis 插件。两者都能推动“读取代码 → 修改 → 运行测试”，但定位一次错误要问不同的问题：在 Pi 里先找活动分支与请求变换，在 DSH 里先找当前 profile、step 和对应事件序号。[Pi 的会话与循环](pi-agent.md) · [DSH 的插件与事件](deepseek-harness.md)

| 研究问题 | Codex CLI（11 月） | Claude Code（11 月，非官方还原） | Pi v1.8.0（12 月） | DSH 0.2.3-alpha.3（12 月，预览） |
|---|---|---|---|---|
| 谁让模型继续工作？ | Session 的 turn 循环消费模型与工具事件。[C-loop] | queryLoop 维护状态，工具结果和停止钩子参与决定。[R-loop]、[R-stop] | 内层处理工具结果和 steering，待结束时取 follow-up。 | turn 内按 step 准入，检查根工具注册表的结算和 next-step 队列。 |
| 下一次请求读什么？ | live history 在预算内投影。[C-history] | 活动消息链经 API 层整理。[R-api] | 当前叶子的祖先路径，最近压缩摘要和保留的消息。 | Session 中当前可见的消息、请求头与工具声明历史。 |
| 谁决定能否执行？ | ToolOrchestrator 协调审批与执行环境。[C-policy] | 工具权限检查与 shell 沙箱各管一层。[R-policy]、[D-r-sandbox] | 已启用工具先做参数校验，扩展可拦截；系统权限来自进程。 | 工具策略可要求审批，allow 后检查 guards，再调用工具后端。 |
| 遇到中断从哪里读？ | 从会话记录恢复语义状态。[C-resume] | 从 transcript 恢复活动链。[R-resume] | 按分支重建。所研究的适配器会给缺少结果的调用补错误消息。 | 按日志尾部修复。记录中已有工具开始而缺结果时，标记结果未知。 |

表中 Pi 和 DSH 两列可按维度在离线图解中打开对应的固定源码。四份快照没有统一的模型、权限和运行时，无法由这些机制比较推断任务成功率或成本。[可检索的 11 个维度](visual/index.html#compare) · [固定版本](../sources.lock.json)

### 三个中断位置，一项可复现实验

输入取自同一个假想的文件读取调用。Pi 运行 OpenAI Completions 路径使用的消息变换，DSH 运行 resume 使用的日志闭合函数。两边均直接导入固定源码。开始标记是 DSH 的独立事件，因此前两行交给 Pi 的消息相同。

| 中断处 | Pi 给下一次请求的工具结果 | DSH 为会话追加的内容 |
|---|---|---|
| 模型提出调用，尚无开始记录 | 原调用 ID 的错误消息 `No result provided` | `TOOL_NOT_STARTED`，再闭合 step 和 turn |
| 已登记开始，缺少结果 | 同一错误消息 | `TOOL_OUTCOME_UNKNOWN`，再闭合 step 和 turn |
| 已登记成功结果，step 尚未结束 | 保留原结果，只有一条 | 只闭合 step 和 turn |

第一、二行之间的区别说明了为什么执行日志要记录开始时刻。如果要判断文件是否已经改动，请求用的错误占位符与“结果未知”都不足以代替对文件的检查。此处观察的是合成历史的函数输出，完整的 `chunked` 任务轨迹属于源码重建。[复现脚本](experiments/tool-result-recovery.mjs) · [原始结果](experiments/tool-result-recovery.json) · [交互恢复图解](visual/index.html#recovery)

<!-- fixed-source-references -->
[C-agent-read]: https://github.com/openai/codex/blob/ad1dbba32db4b0204d2f769c762f329dc37c8895/codex-rs/core/src/agents_md.rs#L132-L185
[C-agent-refresh]: https://github.com/openai/codex/blob/ad1dbba32db4b0204d2f769c762f329dc37c8895/codex-rs/core/src/agents_md_manager.rs#L65-L155
[C-agents]: https://github.com/openai/codex/blob/ad1dbba32db4b0204d2f769c762f329dc37c8895/codex-rs/core/src/agents_md.rs#L199-L301
[C-client]: https://github.com/openai/codex/blob/ad1dbba32db4b0204d2f769c762f329dc37c8895/codex-rs/core/src/client.rs#L1163-L1178
[C-compact]: https://github.com/openai/codex/blob/ad1dbba32db4b0204d2f769c762f329dc37c8895/codex-rs/core/src/session/turn.rs#L1683-L1768
[C-config]: https://github.com/openai/codex/blob/ad1dbba32db4b0204d2f769c762f329dc37c8895/codex-rs/config/src/config_layer_source.rs#L30-L50
[C-entry]: https://github.com/openai/codex/blob/ad1dbba32db4b0204d2f769c762f329dc37c8895/codex-rs/cli/src/main.rs#L1037-L1072
[C-exec]: https://github.com/openai/codex/blob/ad1dbba32db4b0204d2f769c762f329dc37c8895/codex-rs/core/src/tools/handlers/unified_exec/exec_command.rs#L133-L246
[C-exec-entry]: https://github.com/openai/codex/blob/ad1dbba32db4b0204d2f769c762f329dc37c8895/codex-rs/exec/src/lib.rs#L1039-L1050
[C-followup]: https://github.com/openai/codex/blob/ad1dbba32db4b0204d2f769c762f329dc37c8895/codex-rs/core/src/session/turn.rs#L690
[C-history]: https://github.com/openai/codex/blob/ad1dbba32db4b0204d2f769c762f329dc37c8895/codex-rs/core/src/context_manager/history.rs#L616-L735
[C-loop]: https://github.com/openai/codex/blob/ad1dbba32db4b0204d2f769c762f329dc37c8895/codex-rs/core/src/session/turn.rs#L641-L913
[C-memory]: https://github.com/openai/codex/blob/ad1dbba32db4b0204d2f769c762f329dc37c8895/codex-rs/memories/write/src/start.rs#L20-L93
[C-model]: https://github.com/openai/codex/blob/ad1dbba32db4b0204d2f769c762f329dc37c8895/codex-rs/core/src/session/mod.rs#L786-L813
[C-pairing]: https://github.com/openai/codex/blob/ad1dbba32db4b0204d2f769c762f329dc37c8895/codex-rs/core/src/context_manager/history.rs#L1169-L1186
[C-parallel]: https://github.com/openai/codex/blob/ad1dbba32db4b0204d2f769c762f329dc37c8895/codex-rs/core/src/tools/parallel.rs#L272-L365
[C-patch]: https://github.com/openai/codex/blob/ad1dbba32db4b0204d2f769c762f329dc37c8895/codex-rs/core/src/tools/handlers/apply_patch.rs#L478-L625
[C-policy]: https://github.com/openai/codex/blob/ad1dbba32db4b0204d2f769c762f329dc37c8895/codex-rs/core/src/tools/orchestrator.rs#L133-L239
[C-policy-retry]: https://github.com/openai/codex/blob/ad1dbba32db4b0204d2f769c762f329dc37c8895/codex-rs/core/src/tools/orchestrator.rs#L390-L620
[C-process]: https://github.com/openai/codex/blob/ad1dbba32db4b0204d2f769c762f329dc37c8895/codex-rs/core/src/unified_exec/mod.rs#L146-L195
[C-prompt]: https://github.com/openai/codex/blob/ad1dbba32db4b0204d2f769c762f329dc37c8895/codex-rs/core/src/session/turn.rs#L1842-L1943
[C-record]: https://github.com/openai/codex/blob/ad1dbba32db4b0204d2f769c762f329dc37c8895/codex-rs/core/src/session/mod.rs#L4117-L4148
[C-registry]: https://github.com/openai/codex/blob/ad1dbba32db4b0204d2f769c762f329dc37c8895/codex-rs/core/src/tools/registry.rs#L729-L1040
[C-resume]: https://github.com/openai/codex/blob/ad1dbba32db4b0204d2f769c762f329dc37c8895/codex-rs/core/src/session/mod.rs#L1735-L1806
[C-snapshot]: https://github.com/openai/codex/blob/ad1dbba32db4b0204d2f769c762f329dc37c8895/codex-rs/Cargo.toml#L175
[C-state]: https://github.com/openai/codex/blob/ad1dbba32db4b0204d2f769c762f329dc37c8895/codex-rs/core/src/state/session.rs#L72
[C-store]: https://github.com/openai/codex/blob/ad1dbba32db4b0204d2f769c762f329dc37c8895/codex-rs/thread-store/src/local/mod.rs#L134
[C-tools]: https://github.com/openai/codex/blob/ad1dbba32db4b0204d2f769c762f329dc37c8895/codex-rs/core/src/tools/router.rs#L99-L230
[D-c-agents]: https://developers.openai.com/codex/guides/agents-md
[D-c-config]: https://developers.openai.com/codex/config-basic
[D-c-memory]: https://developers.openai.com/codex/customization/memories
[D-c-release]: https://github.com/openai/codex/releases/tag/rust-v0.167.0
[D-c-sandbox]: https://developers.openai.com/codex/agent-approvals-security
[D-c-subagents]: https://developers.openai.com/codex/agent-configuration/subagents
[D-c-win]: https://developers.openai.com/codex/windows
[D-r-memory]: https://code.claude.com/docs/en/memory#agentsmd
[D-r-release]: https://github.com/anthropics/claude-code/releases/tag/v2.1.318
[D-r-sandbox]: https://code.claude.com/docs/en/sandboxing
[D-r-setup]: https://code.claude.com/docs/en/setup
[D-r-works]: https://code.claude.com/docs/en/how-claude-code-works
[R-api]: https://github.com/jwuang/claude-code-sourcemap/blob/a8a678cb6244e6770e1e421767ff0987a1d95549/restored-src/src/services/api/claude.ts#L1265-L1301
[R-auto]: https://github.com/jwuang/claude-code-sourcemap/blob/a8a678cb6244e6770e1e421767ff0987a1d95549/restored-src/src/services/compact/autoCompact.ts#L241-L349
[R-cache]: https://github.com/jwuang/claude-code-sourcemap/blob/a8a678cb6244e6770e1e421767ff0987a1d95549/restored-src/src/services/api/claude.ts#L3063-L3109
[R-compact]: https://github.com/jwuang/claude-code-sourcemap/blob/a8a678cb6244e6770e1e421767ff0987a1d95549/restored-src/src/services/compact/compact.ts#L299-L340
[R-context]: https://github.com/jwuang/claude-code-sourcemap/blob/a8a678cb6244e6770e1e421767ff0987a1d95549/restored-src/src/utils/api.ts#L449
[R-deps]: https://github.com/jwuang/claude-code-sourcemap/blob/a8a678cb6244e6770e1e421767ff0987a1d95549/restored-src/src/query/deps.ts#L20
[R-edit]: https://github.com/jwuang/claude-code-sourcemap/blob/a8a678cb6244e6770e1e421767ff0987a1d95549/restored-src/src/tools/FileEditTool/FileEditTool.ts#L275-L468
[R-entry]: https://github.com/jwuang/claude-code-sourcemap/blob/a8a678cb6244e6770e1e421767ff0987a1d95549/restored-src/src/main.tsx#L585
[R-exec]: https://github.com/jwuang/claude-code-sourcemap/blob/a8a678cb6244e6770e1e421767ff0987a1d95549/restored-src/src/services/tools/toolExecution.ts#L599
[R-followup]: https://github.com/jwuang/claude-code-sourcemap/blob/a8a678cb6244e6770e1e421767ff0987a1d95549/restored-src/src/query.ts#L551-L568
[R-instructions]: https://github.com/jwuang/claude-code-sourcemap/blob/a8a678cb6244e6770e1e421767ff0987a1d95549/restored-src/src/utils/claudemd.ts#L790-L934
[R-loop]: https://github.com/jwuang/claude-code-sourcemap/blob/a8a678cb6244e6770e1e421767ff0987a1d95549/restored-src/src/query.ts#L181-L307
[R-memory]: https://github.com/jwuang/claude-code-sourcemap/blob/a8a678cb6244e6770e1e421767ff0987a1d95549/restored-src/src/memdir/memdir.ts#L34-L245
[R-memory-path]: https://github.com/jwuang/claude-code-sourcemap/blob/a8a678cb6244e6770e1e421767ff0987a1d95549/restored-src/src/memdir/paths.ts#L21-L76
[R-micro]: https://github.com/jwuang/claude-code-sourcemap/blob/a8a678cb6244e6770e1e421767ff0987a1d95549/restored-src/src/services/compact/microCompact.ts#L253-L292
[R-model]: https://github.com/jwuang/claude-code-sourcemap/blob/a8a678cb6244e6770e1e421767ff0987a1d95549/restored-src/src/utils/model/model.ts#L51-L97
[R-nested]: https://github.com/jwuang/claude-code-sourcemap/blob/a8a678cb6244e6770e1e421767ff0987a1d95549/restored-src/src/utils/attachments.ts#L1777-L1842
[R-next]: https://github.com/jwuang/claude-code-sourcemap/blob/a8a678cb6244e6770e1e421767ff0987a1d95549/restored-src/src/query.ts#L1715
[R-output]: https://github.com/jwuang/claude-code-sourcemap/blob/a8a678cb6244e6770e1e421767ff0987a1d95549/restored-src/src/utils/toolResultStorage.ts#L137-L410
[R-parallel]: https://github.com/jwuang/claude-code-sourcemap/blob/a8a678cb6244e6770e1e421767ff0987a1d95549/restored-src/src/services/tools/StreamingToolExecutor.ts#L129-L150
[R-policy]: https://github.com/jwuang/claude-code-sourcemap/blob/a8a678cb6244e6770e1e421767ff0987a1d95549/restored-src/src/utils/permissions/permissions.ts#L1158-L1320
[R-readme]: https://github.com/jwuang/claude-code-sourcemap/blob/a8a678cb6244e6770e1e421767ff0987a1d95549/README.md#L5-L23
[R-request]: https://github.com/jwuang/claude-code-sourcemap/blob/a8a678cb6244e6770e1e421767ff0987a1d95549/restored-src/src/query.ts#L659
[R-resume]: https://github.com/jwuang/claude-code-sourcemap/blob/a8a678cb6244e6770e1e421767ff0987a1d95549/restored-src/src/utils/sessionRestore.ts#L409-L500
[R-session]: https://github.com/jwuang/claude-code-sourcemap/blob/a8a678cb6244e6770e1e421767ff0987a1d95549/restored-src/src/utils/sessionStorage.ts#L198
[R-settings]: https://github.com/jwuang/claude-code-sourcemap/blob/a8a678cb6244e6770e1e421767ff0987a1d95549/restored-src/src/utils/settings/settings.ts#L527-L677
[R-shell]: https://github.com/jwuang/claude-code-sourcemap/blob/a8a678cb6244e6770e1e421767ff0987a1d95549/restored-src/src/utils/Shell.ts#L181-L316
[R-stop]: https://github.com/jwuang/claude-code-sourcemap/blob/a8a678cb6244e6770e1e421767ff0987a1d95549/restored-src/src/query.ts#L1223-L1305
[R-subagent]: https://github.com/jwuang/claude-code-sourcemap/blob/a8a678cb6244e6770e1e421767ff0987a1d95549/restored-src/src/tools/AgentTool/runAgent.ts#L660-L815
[R-task]: https://github.com/jwuang/claude-code-sourcemap/blob/a8a678cb6244e6770e1e421767ff0987a1d95549/restored-src/src/Task.ts#L15-L57
[R-tools]: https://github.com/jwuang/claude-code-sourcemap/blob/a8a678cb6244e6770e1e421767ff0987a1d95549/restored-src/src/tools.ts#L193
