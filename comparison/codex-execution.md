# Codex CLI 执行、权限与扩展：固定快照研究

研究日期：2026-11-06。对象是 `openai/codex@ad1dbba32db4b0204d2f769c762f329dc37c8895` 中的 CLI/core 执行路径。下述“源码证实”仅指该快照；feature 默认值不代表远端账户、模型目录或实际 CLI 配置。未运行模型、未构建 Rust，未做平台实验。

## 1. 核心设计：模型提出动作，程序负责接纳和执行

Coding Agent 需要的不仅是工具函数，而是把工具请求变成可追踪、可取消、受权限约束的工作。此快照把职责拆为：

```mermaid
flowchart LR
    M[模型输出 tool call] --> R[ToolRouter: 名称/暴露面]
    R --> G[ToolCallRuntime: 并发门控/取消]
    G --> D[ToolRegistry: 类型检查/PreToolUse]
    D --> H[具体 Handler: 解析参数]
    H --> P[ToolOrchestrator: 审批与沙箱]
    P --> E[执行器: 本地进程或 exec-server]
    E --> O[有界输出/退出状态/session_id]
    O --> K[PostToolUse/轨迹/结果编码]
    K --> M
    H --> MCP[MCP 调用与单独审批]
    MCP --> S[MCP Server: 自己的执行与授权边界]
    S --> K
```

这张图是基于源码重建的概念图，不表示所有工具都必经进程沙箱。例如 MCP 调用走它自己的调用与审批路径，不应声称本地文件沙箱约束远端 MCP 服务。[源码证实：`ToolCallRuntime::handle_tool_call_with_source`][CE3]、[`ToolRegistry::dispatch_any_with_state`][CE2]、[`handle_mcp_tool_call`][CE11]。

## 2. 工具定义、暴露、分派和并发

**解决的问题**：同一工具可能直接暴露给模型、延迟搜索发现、仅从 Code Mode 调用或完全隐藏；工具目录必须和真实可执行 runtime 保持一致。`ToolRouter` 同时持有 `registry`、`model_visible_specs`、`tool_mode`、`code_mode_tool_names`。源码里的工具不一定进入本次模型请求。[源码证实：`ToolRouter` 字段与 `exposes_tool`][CE1]

`spec_plan` 根据模型能力、feature、工具策略、执行环境和 MCP binding 建目录。`add_shell_tools` 先检查 ShellTool、模型 shell_type 和策略，再注册 `ExecCommandHandler` 与 `WriteStdinHandler`；UnifiedExec 被政策禁用时可退回 completion-only handler。`apply_patch` 只有模型信息中 `apply_patch_tool_type` 存在才注册。[源码证实：`add_shell_tools`][CE4]、[`add_core_utility_tools`][CE5]

**输入/输出**：输入是 `ToolCall { tool_name, call_id, payload, ... }`；runtime 形成 `ToolInvocation`；成功结果被转成与 call_id 配对的模型输入项。未知工具返回 `RespondToModel`，payload 类型不兼容可以是 `Fatal`。这使“模型请求一个不存在的工具”通常成为可修正反馈，而不是直接使整个执行器崩溃。[源码证实：`dispatch_any_with_state`][CE2]、[`handle_tool_call`][CE3]

**控制权与状态**：模型决定想调用什么；程序决定工具是否暴露、参数是否匹配、何时允许并发。`ToolCallRuntime` 的 `Arc<RwLock<()>>` 为声明可并行的工具取读锁，其他工具取写锁。并行不是仅凭提示词约定；tool 支持标记决定门控，模型提交的依赖顺序仍是任务正确性的来源。[源码证实：并发 admission][CE6]

短片段（仅展示核心意图）：

```rust
let guard = if supports_parallel {
    Either::Left(lock.read().await)
} else {
    Either::Right(lock.write().await)
};
```

真实代码还包有 tracing、取消检查和生命周期通知，不能把该片段当完整实现。[源码证实：同上][CE6]

## 3. 终端、编辑、搜索与后台状态

| 路径 | 关键机制和状态 | 失败/恢复边界 |
|---|---|---|
| `exec_command` | `ExecCommandHandler` 解析 cmd/cwd/tty/权限等，`UnifiedExecProcessManager` 管理进程；等待窗口内未结束则返回 `session_id`，后续 `write_stdin` 轮询/写入 | `yield_time_ms` 是本次等待窗口，不等于强制杀死进程的超时；completion-only 模式则超时/取消会终止，不提供恢复句柄 |
| `write_stdin` | 查找 ProcessStore 中的进程，输入为空可仅等待新输出；`ProcessEntry` 保存 cwd、environment、permissions、network_approval 和最后使用时间 | 无效/已清理 id 返回 UnknownProcessId；非空 stdin 也有权限审查逻辑，不能把已批准 shell 当无限授权 |
| `apply_patch` | 先 parse + verify，结合 cwd 和环境 filesystem 构造 verified patch，再走同一 ToolOrchestrator，产生差异与事件 | 格式/匹配错误回模型；错误路径也读取 committed_delta，不能假定失败等于完全没有文件变动 |
| 搜索/读取 | CLI 常通过终端运行 `rg`、`cat` 等；实际工具目录还可能有其他插件/环境工具 | 外部命令不存在或退出非零要读工具结果修正；不能假定所有环境自带 rg |

[源码证实：`ExecCommandHandler::handle_call`][CE7]、[`ProcessStore`/`ProcessEntry`][CE8]、[`write_stdin_inner`][CE9]、[`prepare_patch_request` 与 `execute_prepared_patch`][CE10]。搜索命令的意图还在 registry 中被解析为 read/list_files/search/unknown 用于指标，这不等于 shell 字符串已被完全理解为安全动作。[源码证实：registry command_category][CE2]

输出有两层预算：进程输出缓冲 caps 与模型可见截断策略。本快照 `UNIFIED_EXEC_OUTPUT_MAX_BYTES=1 MiB`、默认输出 token budget 10,000、进程上限 64；结果携带 chunk_id、wall_time、exit_code、original_token_count、process_id。超过上限会挑选进程清理，不能把 session_id 当长期稳定的任务 ID。[源码证实：常量][CE12]、[`ExecCommandToolOutput` 构造][CE13]、[`store_process`][CE14]、[`prune_processes_if_needed`][CE42]

**跨会话边界**：ProcessStore 是进程内 Mutex<HashMap>，里面是 Arc<process> 等运行句柄；对话恢复和恢复 OS 进程不是同一能力。这里只能证实本地进程管理器的状态结构，不能据此承诺重启后继续任意终端任务。远端 executor 若另有持久任务协议需另查。[源码证实：ProcessStore][CE8]；“不应承诺恢复任意活进程”是基于该状态边界的合理推断。

## 4. 权限不是提示词：审批、OS 沙箱、网络分别生效

**审批**回答“这次意图是否被授权”；**沙箱**回答“即使程序运行，OS/执行环境准许它触及哪些资源”；**网络政策**回答“哪些外连可以建立”。它们互补，批准命令不必然取消文件/网络约束。[源码证实：`ToolOrchestrator::run`][CE15]

调用链是 `Handler -> ToolRuntime request -> ToolOrchestrator::run -> exec_approval_requirement -> Session::request_approval -> SandboxManager -> run_attempt -> tool.run`。输入含执行意图和环境 policy；输出是执行结果或拒绝/错误。`Forbidden` 直接返回；`NeedsApproval`/`NeedsHumanApproval` 请求审批；strict auto-review 即使遇到 Skip 也可能要求审查。审批状态受程序和 reviewer 控制，模型只能请求。[源码证实：审批 switch][CE15]

沙箱拒绝后有特定 escalation 分支：先判断错误是否 `SandboxErr::Denied`，再判断工具是否允许升级以及 approval policy 是否允许；不是每个命令失败都自动关闭沙箱重跑。当前逻辑明确 Guardian 审批只覆盖已审核的权限，提权重试需要重新审核。网络政策明确拒绝且没有可申请例外的上下文时直接返回。[源码证实：失败分支与重审][CE16]

| 平台 | 此源码快照证实的边界 | 对 Windows 11 + WSL2 学习者的含义 |
|---|---|---|
| Linux / WSL2 中的 Linux CLI | 平台选择 LinuxSeccomp；Linux helper 组合 `no_new_privs`、seccomp 与 bubblewrap 文件隔离 | WSL2 中跑 Linux 版本时研究这条路径；不是 Windows restricted-token 路径 |
| 原生 Windows CLI | `WindowsRestrictedToken`；还存在 WindowsMxc 分支；managed networking 要求 elevated backend | 需记录实际 backend/权限设置；不能把 Linux 行为搬到 PowerShell 原生环境 |
| macOS | `MacosSeatbelt` | 仅供对照，本研究无 macOS 实验 |
| WSL1 | bubblewrap 必需的 user namespace 不支持，源码明确要求 WSL2 | 不把 WSL1 和 WSL2 混为同一支持状态 |

[源码证实：`get_platform_sandbox`][CE17]、[Linux helper][CE18]、[Windows networking backend 检查][CE19]、[WSL1 说明][CE20]。这些平台结论不是本次执行实验；WSL2 文件系统路径、挂载和隔离效果仍需在用户机器上验证。

MCP 的批准与 OS 沙箱必须独立理解：`McpHandler` 捕获当前 binding 与 output limit，等待服务器就绪，执行 `handle_mcp_tool_call`；最终通过 `PreparedMcpCall::call_with_preparation` 调用服务。返回内容受 truncation policy 控制。服务在本地进程还是远端、拥有什么凭据，决定它真实能影响什么。[源码证实：MCP handler][CE21]、[调用服务][CE11]；“本地 shell 沙箱不能自动隔离远端服务副作用”为架构推断。

## 5. 扩展层不是同一个东西

| 机制 | 扩展哪层 | 发现/触发与状态 | 失败与边界 |
|---|---|---|---|
| Skills | 可按需装配的指令/资源工作流 | 用户 `~/.agents/skills`、项目 root→cwd 的 `.agents/skills`、兼容 `$CODEX_HOME/skills`、配置层和 plugin roots；目录先发现 metadata，选中后 `load_skill_prompts` 读取正文形成 context fragment | 读取失败形成 warning；部分 agent plugin 正文可被截断；存在 skill 不意味着模型每轮必遵循其语义 |
| MCP | 可调用能力及其协议/资源 | MCP binding 工具目录进入 registry，可 deferred discovery；server readiness 与实际调用独立 | server/传输/服务端授权错误需要传播；不把 tool schema 当授权证明 |
| Plugins | 打包/分发 Skills、MCP、Hooks 等 | PluginsManager 按配置与授权准备 enabled 插件、skill snapshots、MCP server names、hooks | 安装、启用、认证、工具进入本轮目录是不同状态 |
| Hooks | 程序生命周期拦截/反馈 | SessionStart、UserPromptSubmit、PreToolUse、PostToolUse、Stop、Interrupt、Pre/PostCompact 等由 harness 调用；command handler 接收事件 JSON，带超时 | PreToolUse 可阻止执行/修改输入；PostToolUse block 只阻止结果接受，不能撤销已完成副作用 |
| `update_plan` | 模型可维护、UI 可展示的检查清单 | 参数解析后产生 `EventMsg::PlanUpdate` | 不是自动任务调度器、不能保证每项完成；此 handler 明确在 ModeKind::Plan 下禁用 |

[源码证实：skill roots][CE22]、[metadata/正文加载][CE23]、[PluginsManager][CE24]、[插件汇总字段][CE41]、[PreToolUse][CE25]、[其他 hooks 生命周期][CE40]、[plan handler][CE26]。

**非常关键的版本注记**：本快照 `CodexHooks` 是 Stable/default true；旧 `plugin_hooks` flag 是 Removed/default false，不等于插件 Hooks 已不存在。[源码证实：旧 flag][CE43]`hooks::engine::dispatcher::execute_handler` 实际处理 Command 与 McpTool；不能把 schema 中出现的 Prompt/Agent enum 名称当作已实现的 handler。[源码证实：feature 表][CE27]、[dispatcher][CE28]

## 6. 子 Agent、并行和交接

**解决的问题**：把长任务拆成上下文更小的独立工作单元，同时保留父子所有权、生命周期和结果回传。`add_collaboration_tools` 根据 `multi_agent_version`、模型与 config 选择 V1 或 V2；V2 有 spawn/list/send_message/followup/interrupt/wait 等 handler。任务分解仍由模型/用户决定，程序处理资源和状态。[源码证实：注册与 gates][CE29]

V2 `spawn_agent` 的输入包括 message、task_name、agent_type、model、reasoning_effort、fork_turns。`fork_turns` 默认 all，none 表示新上下文，all 表示 FullHistory；该快照还兼容整数但实际仍全历史，不是严格只继承 N 轮。随后 `thread_spawn::spawn/prepare` 构造 child config/source，交给 AgentControl；spawn 时预留 slot/residency 并管理父子记录；恢复时检查父所有权和执行策略一致性。[源码证实：spawn handler][CE30]、[`thread_spawn`][CE31]、[AgentControl slot reservation][CE32]、[resume 所有权/策略检查][CE39]

不能从有 V2 代码推导默认每个 CLI 都启用 V2：此快照 `MultiAgentV2` Stable/default false，旧 `multi_agent` Deprecated/default true；最终值还受模型目录/config 限制。V1 的工具名和行为与 V2 不能混写。[源码证实：feature defaults][CE33]

**共享文件不是隔离上下文**：fork/new history 控制模型输入的继承，并不自动为工作目录创建独立 Git worktree。若需要防止两个 Agent 编辑冲突，应由任务设计明确文件所有权/独立 worktree；此句是针对机制边界的迁移建议，不是声称源码自动提供该隔离。

## 7. 失败、取消与重复执行：需要区分三个层次

1. 工具调用失败可被编码成正常 tool result，让模型看错误调整参数；`FunctionCallError::Fatal` 才提升为本轮 fatal。不是所有失败都会自动 retry。[源码证实：`ToolCallRuntime::handle_tool_call`][CE3]
2. 取消由 CancellationToken、AbortOnDropHandle 与工具 lifecycle 处理；少数工具可声明 finishes_on_cancellation，以完成必要收尾。工具已开始产生副作用时，取消不等于回滚。[源码证实：parallel admission/dispatch][CE6]、[registry 生命周期][CE2]
3. `InvocationReservation::reserve` 在 V2 且有 HostToolInvocationLookup 时，以 `(turn_id, call_id)` 保留活动 ID，拒绝“同 turn 的该 ID 正在活动”；终态会释放。它不是持久事务账本，也不是跨进程 exactly-once。失败后模型发出新 call_id 或断线重试仍需检查外部实际状态。[源码证实：reservation][CE34]、[终态释放][CE6]

短片段（源码中的显式边界）：

```rust
// A PostToolUse block rejects the result, not the already-completed tool execution.
```

这行注释直接解释为什么“没有接受到成功结果”不能等价“动作没发生”。[源码证实：registry L987][CE35]

迁移到个人项目：为工具保留 `planned/running/succeeded/failed/unknown` 状态，副作用工具记录幂等键和结果；进程崩溃时把 in-flight 标为 unknown，先查询文件/外部状态，再决定重试。该建议由上述缺口推导，不代表 Codex 已承诺这套事务语义。

## 8. 可观测性与不能确认的部分

`codex exec --json` 的 JSONL 包含 `thread.started`、`turn.started/completed/failed`、`item.started/updated/completed` 和 error；completed usage 含 input、cached input、cache write、output、reasoning output 计数。工具项有 command/file change/MCP/collaboration 等。TUI 有 `codex-tui.log`；工具 registry 发 telemetry、decision 和 result。工具 call_trace 特意只记录 ID 与名字，不记录参数/输出。[源码证实：事件 schema][CE36]、[TUI 文件名][CE37]、[call_trace][CE38]

这些足以观察“调用了什么、何时完成、退出状态、模型报告的 token 用量”；不能观察模型的私有推理过程、远端服务内部实现、服务端真实缓存决策、未暴露的模型内部状态。reasoning token 计数不等于可访问推理内容。普通 JSONL 也不保证含每次完整原始 API request，因此“最终回答说看过规则”不能替代 request 抓取或源码证据。

## 9. 单步执行伪代码（概念抽象，不是原函数）

```python
async def execute_tool(call, step):
    runtime = step.router.resolve(call.name)  # 由本轮目录约束
    reserve_active_call_id_if_supported(call.id)
    async with concurrency_gate(runtime.parallel_safe):
        invocation = decode_and_validate(call, step)
        invocation = await pre_tool_hook(invocation)  # 可拒绝/修改
        if runtime.is_process_or_patch:
            approval = await resolve_approval(invocation)
            if approval.denied:
                return tool_error(call.id, approval.reason)
            result = await run_in_selected_sandbox(invocation)
            # 仅明确的 sandbox denial 且策略允许才申请升级/重试
        elif runtime.is_mcp:
            result = await approved_mcp_binding_call(invocation)
        else:
            result = await runtime.execute(invocation)
        result = await post_tool_hook(result)  # 无法撤销副作用
        emit_lifecycle_and_metrics(call, result)
        return encode_bounded_tool_result(call.id, result)
```

其中网络审批、取消收尾、policy snapshots 和工具结果格式在真实代码中更细；不能把本伪代码用作安全隔离的完整实现。[源码证实的依据：CE2、CE6、CE15、CE21；伪代码本身为概念重建]

## 固定来源导航

[CE1]: https://github.com/openai/codex/blob/ad1dbba32db4b0204d2f769c762f329dc37c8895/codex-rs/core/src/tools/router.rs#L99-L230
[CE2]: https://github.com/openai/codex/blob/ad1dbba32db4b0204d2f769c762f329dc37c8895/codex-rs/core/src/tools/registry.rs#L729-L1040
[CE3]: https://github.com/openai/codex/blob/ad1dbba32db4b0204d2f769c762f329dc37c8895/codex-rs/core/src/tools/parallel.rs#L108-L165
[CE4]: https://github.com/openai/codex/blob/ad1dbba32db4b0204d2f769c762f329dc37c8895/codex-rs/core/src/tools/spec_plan.rs#L1275-L1306
[CE5]: https://github.com/openai/codex/blob/ad1dbba32db4b0204d2f769c762f329dc37c8895/codex-rs/core/src/tools/spec_plan.rs#L1458-L1461
[CE6]: https://github.com/openai/codex/blob/ad1dbba32db4b0204d2f769c762f329dc37c8895/codex-rs/core/src/tools/parallel.rs#L272-L365
[CE7]: https://github.com/openai/codex/blob/ad1dbba32db4b0204d2f769c762f329dc37c8895/codex-rs/core/src/tools/handlers/unified_exec/exec_command.rs#L133-L246
[CE8]: https://github.com/openai/codex/blob/ad1dbba32db4b0204d2f769c762f329dc37c8895/codex-rs/core/src/unified_exec/mod.rs#L146-L195
[CE9]: https://github.com/openai/codex/blob/ad1dbba32db4b0204d2f769c762f329dc37c8895/codex-rs/core/src/unified_exec/process_manager.rs#L892-L1060
[CE10]: https://github.com/openai/codex/blob/ad1dbba32db4b0204d2f769c762f329dc37c8895/codex-rs/core/src/tools/handlers/apply_patch.rs#L478-L625
[CE11]: https://github.com/openai/codex/blob/ad1dbba32db4b0204d2f769c762f329dc37c8895/codex-rs/core/src/mcp_tool_call.rs#L490-L550
[CE12]: https://github.com/openai/codex/blob/ad1dbba32db4b0204d2f769c762f329dc37c8895/codex-rs/core/src/unified_exec/mod.rs#L68-L79
[CE13]: https://github.com/openai/codex/blob/ad1dbba32db4b0204d2f769c762f329dc37c8895/codex-rs/core/src/unified_exec/process_manager.rs#L855-L874
[CE14]: https://github.com/openai/codex/blob/ad1dbba32db4b0204d2f769c762f329dc37c8895/codex-rs/core/src/unified_exec/process_manager.rs#L1248-L1306
[CE15]: https://github.com/openai/codex/blob/ad1dbba32db4b0204d2f769c762f329dc37c8895/codex-rs/core/src/tools/orchestrator.rs#L133-L239
[CE16]: https://github.com/openai/codex/blob/ad1dbba32db4b0204d2f769c762f329dc37c8895/codex-rs/core/src/tools/orchestrator.rs#L390-L620
[CE17]: https://github.com/openai/codex/blob/ad1dbba32db4b0204d2f769c762f329dc37c8895/codex-rs/sandboxing/src/manager.rs#L52-L69
[CE18]: https://github.com/openai/codex/blob/ad1dbba32db4b0204d2f769c762f329dc37c8895/codex-rs/linux-sandbox/src/lib.rs#L1-L5
[CE19]: https://github.com/openai/codex/blob/ad1dbba32db4b0204d2f769c762f329dc37c8895/codex-rs/sandboxing/src/manager.rs#L363-L375
[CE20]: https://github.com/openai/codex/blob/ad1dbba32db4b0204d2f769c762f329dc37c8895/codex-rs/sandboxing/src/bwrap.rs#L30-L33
[CE21]: https://github.com/openai/codex/blob/ad1dbba32db4b0204d2f769c762f329dc37c8895/codex-rs/core/src/tools/handlers/mcp.rs#L227-L354
[CE22]: https://github.com/openai/codex/blob/ad1dbba32db4b0204d2f769c762f329dc37c8895/codex-rs/ext/skills/src/host_roots.rs#L127-L245
[CE23]: https://github.com/openai/codex/blob/ad1dbba32db4b0204d2f769c762f329dc37c8895/codex-rs/ext/skills/src/host_prompt.rs#L61-L115
[CE24]: https://github.com/openai/codex/blob/ad1dbba32db4b0204d2f769c762f329dc37c8895/codex-rs/core-plugins/src/manager.rs#L868-L902
[CE25]: https://github.com/openai/codex/blob/ad1dbba32db4b0204d2f769c762f329dc37c8895/codex-rs/core/src/hook_runtime.rs#L191-L258
[CE26]: https://github.com/openai/codex/blob/ad1dbba32db4b0204d2f769c762f329dc37c8895/codex-rs/core/src/tools/handlers/plan.rs#L65-L99
[CE27]: https://github.com/openai/codex/blob/ad1dbba32db4b0204d2f769c762f329dc37c8895/codex-rs/features/src/lib.rs#L1508-L1512
[CE28]: https://github.com/openai/codex/blob/ad1dbba32db4b0204d2f769c762f329dc37c8895/codex-rs/hooks/src/engine/dispatcher.rs#L205-L242
[CE29]: https://github.com/openai/codex/blob/ad1dbba32db4b0204d2f769c762f329dc37c8895/codex-rs/core/src/tools/spec_plan.rs#L762-L779
[CE30]: https://github.com/openai/codex/blob/ad1dbba32db4b0204d2f769c762f329dc37c8895/codex-rs/core/src/tools/handlers/multi_agents_v2/spawn.rs#L100-L239
[CE31]: https://github.com/openai/codex/blob/ad1dbba32db4b0204d2f769c762f329dc37c8895/codex-rs/core/src/thread_spawn.rs#L97-L205
[CE32]: https://github.com/openai/codex/blob/ad1dbba32db4b0204d2f769c762f329dc37c8895/codex-rs/core/src/agent/control/spawn.rs#L650-L689
[CE33]: https://github.com/openai/codex/blob/ad1dbba32db4b0204d2f769c762f329dc37c8895/codex-rs/features/src/lib.rs#L1635-L1646
[CE34]: https://github.com/openai/codex/blob/ad1dbba32db4b0204d2f769c762f329dc37c8895/codex-rs/core/src/agent/host/invocation.rs#L102-L145
[CE35]: https://github.com/openai/codex/blob/ad1dbba32db4b0204d2f769c762f329dc37c8895/codex-rs/core/src/tools/registry.rs#L987-L1014
[CE36]: https://github.com/openai/codex/blob/ad1dbba32db4b0204d2f769c762f329dc37c8895/codex-rs/exec/src/exec_events.rs#L8-L74
[CE37]: https://github.com/openai/codex/blob/ad1dbba32db4b0204d2f769c762f329dc37c8895/codex-rs/tui/src/lib.rs#L294-L294
[CE38]: https://github.com/openai/codex/blob/ad1dbba32db4b0204d2f769c762f329dc37c8895/codex-rs/core/src/tools/call_trace.rs#L1-L3
[CE39]: https://github.com/openai/codex/blob/ad1dbba32db4b0204d2f769c762f329dc37c8895/codex-rs/core/src/agent/control/spawn.rs#L235-L450
[CE40]: https://github.com/openai/codex/blob/ad1dbba32db4b0204d2f769c762f329dc37c8895/codex-rs/core/src/hook_runtime.rs#L314-L615
[CE41]: https://github.com/openai/codex/blob/ad1dbba32db4b0204d2f769c762f329dc37c8895/codex-rs/core-plugins/src/manager.rs#L505-L514
[CE42]: https://github.com/openai/codex/blob/ad1dbba32db4b0204d2f769c762f329dc37c8895/codex-rs/core/src/unified_exec/process_manager.rs#L1730-L1789
[CE43]: https://github.com/openai/codex/blob/ad1dbba32db4b0204d2f769c762f329dc37c8895/codex-rs/features/src/lib.rs#L1882-L1886
