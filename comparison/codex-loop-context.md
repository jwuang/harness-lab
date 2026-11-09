# Codex CLI：循环、上下文、会话与记忆的源码研究

研究日期：2026-11-06（UTC）。研究对象固定为 `openai/codex@ad1dbba32db4b0204d2f769c762f329dc37c8895`。本笔记只报告静态源码发现，没有执行模型实验。该 checkout 的 workspace `version = "0.0.0"`，工具链要求 Rust 1.95.0，不能据此声称它是某一已发布版本。见 [Cargo.toml:175](https://github.com/openai/codex/blob/ad1dbba32db4b0204d2f769c762f329dc37c8895/codex-rs/Cargo.toml#L175)、[rust-toolchain.toml:2](https://github.com/openai/codex/blob/ad1dbba32db4b0204d2f769c762f329dc37c8895/codex-rs/rust-toolchain.toml#L2)。

## 核心判断

1. **控制权分层，而不是模型独占。** 模型提出下一步及工具参数；程序负责允许哪些工具进入请求、执行、并发、取消、重试、压缩和结束门槛。`run_turn` 在 `model_needs_follow_up || has_pending_input` 时继续；即使模型不再请求工具，Stop hook 仍可要求继续；程序的错误/取消路径也能结束本轮。[源码证实：`run_turn`, turn.rs:659–690、805–913](https://github.com/openai/codex/blob/ad1dbba32db4b0204d2f769c762f329dc37c8895/codex-rs/core/src/session/turn.rs#L659)。这不是一个 `while not assistant_text` 循环。
2. **上下文是会话事件的投影，不是完整历史文件。** live history 截断工具输出，rollout 保留原始 payload；发送前再修复 call/output 配对并按模型模态过滤。[源码证实：`ContextManager::record_annotated_items/for_prompt/normalize_history`](https://github.com/openai/codex/blob/ad1dbba32db4b0204d2f769c762f329dc37c8895/codex-rs/core/src/context_manager/history.rs#L616)。复现时应保留原始事件日志，独立生成有预算的 prompt view。
3. **连续性至少有三层：当前 prompt、可重放 transcript、跨会话 memory。** 保存会话不是训练模型，恢复对话不是恢复操作系统进程。该快照还包含有 feature/config 门控的记忆抽取与 consolidation 管道；不能把源码存在等同于每个用户默认启用。[源码证实：memory 启动门控](https://github.com/openai/codex/blob/ad1dbba32db4b0204d2f769c762f329dc37c8895/codex-rs/memories/write/src/start.rs#L20)、[本地 rollout/SQLite 契约](https://github.com/openai/codex/blob/ad1dbba32db4b0204d2f769c762f329dc37c8895/codex-rs/thread-store/src/local/mod.rs#L134)。

## 1. 启动、配置、模型与目录

问题：CLI flags、用户偏好、项目配置、受管理限制必须得出一个可解释的有效配置；随意最后写入会造成权限/模型来源难追踪。

- `cli/src/main.rs::main` 初始化 build info，经 `arg0_dispatch_or_else` 进入 `dispatch_cli`，解析参数，分发交互 TUI 与 `exec` 等子命令。[源码证实：1037–1072](https://github.com/openai/codex/blob/ad1dbba32db4b0204d2f769c762f329dc37c8895/codex-rs/cli/src/main.rs#L1037)，[exec 分支：1165](https://github.com/openai/codex/blob/ad1dbba32db4b0204d2f769c762f329dc37c8895/codex-rs/cli/src/main.rs#L1165)。交互 TUI 在此快照可启动 embedded app server，故不能把界面代码直接等同于核心 loop。[源码证实：`start_embedded_app_server`](https://github.com/openai/codex/blob/ad1dbba32db4b0204d2f769c762f329dc37c8895/codex-rs/tui/src/lib.rs#L301)。
- `ConfigLayerSource::precedence` 为层级赋数值，低→高：packaged defaults(-10)、MDM(0)、system(10)、enterprise cloud bundle(15)、user(20)、user profile(21)、project(25)、session flags(30)、legacy managed file(40)、legacy managed MDM(50)。后两项是迁移中的兼容层；不要简单宣称“CLI 永远最高”。被禁用的层留有 provenance 但不参加 effective merge。[源码证实：config_layer_source.rs:30–50](https://github.com/openai/codex/blob/ad1dbba32db4b0204d2f769c762f329dc37c8895/codex-rs/config/src/config_layer_source.rs#L30)，[仓库内设计文档：loader/README.md](https://github.com/openai/codex/blob/ad1dbba32db4b0204d2f769c762f329dc37c8895/codex-rs/config/src/loader/README.md#L24)。这是设置合并，不是自然语言指令优先级。
- startup 使用 `ModelsManager::get_default_model(&config.model, ...)`，模型目录允许在线刷新/缓存；无可用模型会产生明确 InvalidRequest。不能从 CLI 版本推定实际模型。[源码证实：session/mod.rs:786–813](https://github.com/openai/codex/blob/ad1dbba32db4b0204d2f769c762f329dc37c8895/codex-rs/core/src/session/mod.rs#L786)。`model_info` 又参与 context budget、输入模态、工具/输出等配置。
- base instruction 顺序：配置显式 `base_instructions` → 恢复的 history 所保存的 base instructions → `render_model_instructions(model_info)`。这是可见的客户端装配路径，不证明服务端没有额外处理。[源码证实：session/mod.rs:899–903](https://github.com/openai/codex/blob/ad1dbba32db4b0204d2f769c762f329dc37c8895/codex-rs/core/src/session/mod.rs#L899)。
- 目录存在于配置、`TurnEnvironmentSelection`、`TurnContext.cwd`；同一会话还可管理多个环境，不应把 shell 里执行一次 `cd` 当成永久修改 host session 的 cwd。`SessionConfiguration` 显式保存 legacy fallback cwd、workspace roots、codex_home。[源码证实：session/session.rs:124–160](https://github.com/openai/codex/blob/ad1dbba32db4b0204d2f769c762f329dc37c8895/codex-rs/core/src/session/session.rs#L124)。

输入：CLI/config layers/模型目录/工作目录；输出：带来源的 config、选定 model info、Session；控制：程序；状态：ConfigLayerStack、SessionConfiguration、SessionState；失败：解析错误/不可用模型使 startup 失败，部分加载问题返回警告。

## 2. 项目指令如何成为上下文

问题：模型不知道仓库测试命令、工程约束；全仓库递归注入既贵又可能混入不相关规则。

- 用户级 provider 在 `$CODEX_HOME` 按 `AGENTS.override.md`、`AGENTS.md` 顺序选择第一个非空内容。provider 缓存 last successful value，失败刷新与“确认不存在”不同。[源码证实：`CodexHomeUserInstructionsProvider`, codex-home/src/instructions/mod.rs:23–79](https://github.com/openai/codex/blob/ad1dbba32db4b0204d2f769c762f329dc37c8895/codex-rs/codex-home/src/instructions/mod.rs#L23)。
- 项目发现 `agents_md_paths` 从当前选择的 cwd 向上寻找项目 marker（默认 marker 由配置 crate 决定），构造 project root→cwd 的祖先链；若找不到 root，只检查 cwd。每个目录选第一个存在文件：`AGENTS.override.md` → `AGENTS.md` → 自定义 fallback。**不递归枚举所有子目录 AGENTS。** [源码证实：agents_md.rs:199–276](https://github.com/openai/codex/blob/ad1dbba32db4b0204d2f769c762f329dc37c8895/codex-rs/core/src/agents_md.rs#L199)、[候选顺序：279–301](https://github.com/openai/codex/blob/ad1dbba32db4b0204d2f769c762f329dc37c8895/codex-rs/core/src/agents_md.rs#L279)。注意项目级选择是“第一个存在文件”，与全局 provider 的“第一个非空内容”细节不同。
- `read_agents_md` 按 root→cwd 顺序加载，共享 `project_doc_max_bytes` 字节预算；过大截断并发出 warning，预算耗尽跳过剩余规则。IO error 会返回上层。[源码证实：132–185](https://github.com/openai/codex/blob/ad1dbba32db4b0204d2f769c762f329dc37c8895/codex-rs/core/src/agents_md.rs#L132)。因此“更深层一定看到所有规则”还取决于预算。
- `AgentsMdManager::refresh` 串行捕获 coherent snapshot；项目 cache 的失效键包含环境选择、信任级别、字节预算。user/thread providers 可自行刷新/缓存。不能据此保证磁盘文件一改就每一步重新读取。[源码证实：agents_md_manager.rs:65–155](https://github.com/openai/codex/blob/ad1dbba32db4b0204d2f769c762f329dc37c8895/codex-rs/core/src/agents_md_manager.rs#L65)。
- AGENTS 被渲染为 contextual user instructions，而非 OS 权限规则。`AgentsMdState::render_diff` 对相同快照不重复注入，变化时用明确的 replacement/removal notice 更新模型视图。[源码证实：world_state/agents_md.rs:11–78](https://github.com/openai/codex/blob/ad1dbba32db4b0204d2f769c762f329dc37c8895/codex-rs/core/src/context/world_state/agents_md.rs#L11)。冲突“应按更具体规则”属于模型需遵循的指令语义；文件发现/字节预算/消息替换是程序强制。

最值得迁移的细节是 **snapshot + provenance + delta**：每次模型采样固定一份规则/环境/工具视图，避免正在执行的工具使用与它看到的说明不同的配置。

## 3. 一轮交互与控制权

关键状态：

|结构|职责|生命周期|
|---|---|---|
|`Session`|thread ID、事件发送、active turn、input queue、services、带锁 SessionState|一个 session；注释声明同时至多一个 running task|
|`SessionState`|history、累计 usage、previous-turn settings、compaction window、pending hook 等|跨 turn 保留的运行时状态，不代表字段全部序列化|
|`TurnContext`|本轮配置/环境/取消与输出约束|一次用户 turn|
|`StepContext`|一次采样的 model/settings、工具 router、环境快照|一次模型 request 及相关工具调用|
|`ContextManager`|model-visible history 及 annotations/retained state|可被压缩/重建|

[源码证实：Session](https://github.com/openai/codex/blob/ad1dbba32db4b0204d2f769c762f329dc37c8895/codex-rs/core/src/session/session.rs#L71)、[SessionState](https://github.com/openai/codex/blob/ad1dbba32db4b0204d2f769c762f329dc37c8895/codex-rs/core/src/state/session.rs#L72)、[TurnContext](https://github.com/openai/codex/blob/ad1dbba32db4b0204d2f769c762f329dc37c8895/codex-rs/core/src/session/turn_context.rs#L346)、[StepContext 在采样处的快照](https://github.com/openai/codex/blob/ad1dbba32db4b0204d2f769c762f329dc37c8895/codex-rs/core/src/session/turn.rs#L1943)。

主链：`run_turn` → 克隆 history → `run_sampling_request` → `history.for_prompt` → `build_prompt` → `try_run_sampling_request` → `ModelClientSession::stream` → 处理 Responses events → `handle_output_item_done` → ToolCallRuntime → 工具结果写回 history → 检查后续/压缩/停止。

[源码证实：history→采样](https://github.com/openai/codex/blob/ad1dbba32db4b0204d2f769c762f329dc37c8895/codex-rs/core/src/session/turn.rs#L641)、[prompt 构造](https://github.com/openai/codex/blob/ad1dbba32db4b0204d2f769c762f329dc37c8895/codex-rs/core/src/session/turn.rs#L1891)、[stream 调用](https://github.com/openai/codex/blob/ad1dbba32db4b0204d2f769c762f329dc37c8895/codex-rs/core/src/session/turn.rs#L2994)、[output 分派](https://github.com/openai/codex/blob/ad1dbba32db4b0204d2f769c762f329dc37c8895/codex-rs/core/src/session/turn.rs#L3274)。

短片段 1（原始源码摘录，核心判断）：

```rust
let needs_follow_up = model_needs_follow_up || has_pending_input;
```

[turn.rs:690](https://github.com/openai/codex/blob/ad1dbba32db4b0204d2f769c762f329dc37c8895/codex-rs/core/src/session/turn.rs#L690)。这让用户在工具运行中发来的补充输入参与下一步；不是等待模型“主动想起”新消息。provider 返回 `end_turn: false` 也会置 continuation。[3604–3606](https://github.com/openai/codex/blob/ad1dbba32db4b0204d2f769c762f329dc37c8895/codex-rs/core/src/session/turn.rs#L3604)。

短片段 2（原始源码摘录，请求合同）：

```rust
tool_choice: "auto".to_string(),
parallel_tool_calls: prompt.parallel_tool_calls && !model_info.use_responses_lite,
store: false,
stream: true,
```

[client.rs:1163–1178](https://github.com/openai/codex/blob/ad1dbba32db4b0204d2f769c762f329dc37c8895/codex-rs/core/src/client.rs#L1163)。`tool_choice:auto` 让模型决定调用建议；可用 schema 集合、执行权限、并行调度仍是程序责任。`store:false` 是请求字段，不足以推断服务商全部数据保留政策。

结束不是“看到任何文本”：只有没有 follow-up 时进入 Stop hooks、legacy after-agent hooks、可选 post-turn compaction，再 break。Stop hook 可给 continuation 文本；若要求 block 却无文本，程序发 warning 并忽略该 block。[805–913](https://github.com/openai/codex/blob/ad1dbba32db4b0204d2f769c762f329dc37c8895/codex-rs/core/src/session/turn.rs#L805)。

## 4. 上下文：构造、裁剪、压缩和缓存是四件事

每次逻辑请求包含：base instructions、history 的 model projection、当前可见 tool specs、输出 schema、model/reasoning/service tier 等请求参数。初始 history 有 world-state/context fragments、developer instructions、扩展 contributors、项目规则和用户请求；文件正文主要通过工具结果进入，而非每轮自动发送全仓库。[源码证实：`build_prompt`](https://github.com/openai/codex/blob/ad1dbba32db4b0204d2f769c762f329dc37c8895/codex-rs/core/src/session/turn.rs#L1842)、[`assemble_initial_context`](https://github.com/openai/codex/blob/ad1dbba32db4b0204d2f769c762f329dc37c8895/codex-rs/core/src/session/mod.rs#L5030)、[`ResponsesApiRequest`](https://github.com/openai/codex/blob/ad1dbba32db4b0204d2f769c762f329dc37c8895/codex-rs/core/src/client.rs#L1163)。其中“不是全仓库自动发送”限定于已追踪的主请求构造路径。

1. **工具输出裁剪**：`record_item_with_metadata` 克隆 item，将 function/custom output 按工具专属 metadata budget 或 model truncation policy 裁剪；完整原件继续进入 rollout。[源码证实：history.rs:655–700](https://github.com/openai/codex/blob/ad1dbba32db4b0204d2f769c762f329dc37c8895/codex-rs/core/src/context_manager/history.rs#L655)、[record_prepared_conversation_items:4117–4148](https://github.com/openai/codex/blob/ad1dbba32db4b0204d2f769c762f329dc37c8895/codex-rs/core/src/session/mod.rs#L4117)。不能声称任何工具的原始 stdout 永远完整：工具层可能已经先裁剪。
2. **协议归一化**：每个 call 要有 output；孤立 output 移除；不支持的图片/音频过滤；无法解析的文件图片替换占位符。目的首先是请求合法性，不是摘要质量。[源码证实：708–735](https://github.com/openai/codex/blob/ad1dbba32db4b0204d2f769c762f329dc37c8895/codex-rs/core/src/context_manager/history.rs#L708)、[1169–1186](https://github.com/openai/codex/blob/ad1dbba32db4b0204d2f769c762f329dc37c8895/codex-rs/core/src/context_manager/history.rs#L1169)。
3. **压缩**：程序按 token status/显式 new-window/异步候选决定 rollover。该快照不是唯一摘要方案：TokenBudget feature 可走 reset；provider 能力可选 remote v2；否则本地 compaction path。不能把远程 opaque compression 的内部算法描述成已开源。[源码证实：turn.rs:740–800](https://github.com/openai/codex/blob/ad1dbba32db4b0204d2f769c762f329dc37c8895/codex-rs/core/src/session/turn.rs#L740)、[1683–1768](https://github.com/openai/codex/blob/ad1dbba32db4b0204d2f769c762f329dc37c8895/codex-rs/core/src/session/turn.rs#L1683)。本地摘要明确收集用户消息和 summary，重建 world-state，并记录 compaction metadata。[compact.rs:397–470](https://github.com/openai/codex/blob/ad1dbba32db4b0204d2f769c762f329dc37c8895/codex-rs/core/src/compact.rs#L397)。摘要请求超窗时删除最旧输入后重试；其他 transient 错误有限退避；取消/预算/fatal 直接返回。[compact.rs:343–392](https://github.com/openai/codex/blob/ad1dbba32db4b0204d2f769c762f329dc37c8895/codex-rs/core/src/compact.rs#L343)。这是有损迁移，保留哪些信息仍受摘要模型影响。
4. **缓存/传输复用**：请求携带 `prompt_cache_key` 和可选 TTL；WebSocket 可使用 `previous_response_id` + incremental items。源码特别区分“logical model-visible request”和“compressed websocket delta”。[源码证实：client.rs:1175–1178](https://github.com/openai/codex/blob/ad1dbba32db4b0204d2f769c762f329dc37c8895/codex-rs/core/src/client.rs#L1175)、[2220–2263](https://github.com/openai/codex/blob/ad1dbba32db4b0204d2f769c762f329dc37c8895/codex-rs/core/src/client.rs#L2220)。cache 命中和服务端 KV 保存细节不是客户端源码能证明的事实；cache 不等于 memory，也不会扩大模型 context window。

短片段 3（原始源码摘录，保护协议不变量）：

```rust
normalize::ensure_call_outputs_present(items);
normalize::remove_orphan_outputs(items);
```

[history.rs:1177–1180](https://github.com/openai/codex/blob/ad1dbba32db4b0204d2f769c762f329dc37c8895/codex-rs/core/src/context_manager/history.rs#L1177)。对个人 Agent，比一上来加入向量数据库更值得先实现。

## 5. 持久化与恢复：不要混淆日志、上下文和记忆

|层|保存什么|恢复用途|限制/失败|
|---|---|---|---|
|Live `ContextManager`|当前可发送的消息投影、usage 等|下一次 request|可能已截断/压缩|
|Rollout JSONL + SQLite metadata|可重放事件与响应；SQLite 辅助查询|resume/fork、usage 展示、context 重建|写失败会记录 error；不能视为所有动作的事务性 exactly-once|
|Compaction summary/checkpoint|摘要、新 window、world-state baseline、来源 IDs|在有限窗口内继续同任务|有损；远程摘要细节未知|
|AGENTS.md|人维护的工程指导|跨会话可再次发现|自然语言规则，不是自动提炼经历|
|Memory artifacts|模型抽取的 rollout summary/raw memory、consolidated read path|后续会话检索经验|feature/config/资格/额度门控；需防陈旧与错误提炼|

[源码证实：LocalThreadStore JSONL/SQLite 契约](https://github.com/openai/codex/blob/ad1dbba32db4b0204d2f769c762f329dc37c8895/codex-rs/thread-store/src/local/mod.rs#L134)，[`persist_rollout_items`](https://github.com/openai/codex/blob/ad1dbba32db4b0204d2f769c762f329dc37c8895/codex-rs/core/src/session/mod.rs#L5310)。

`record_initial_history` 对 resumed history 调用 `apply_rollout_reconstruction`，恢复 previous turn settings、usage 与 interrupted 状态，并对恢复时模型变化给警告。[源码证实：session/mod.rs:1735–1806](https://github.com/openai/codex/blob/ad1dbba32db4b0204d2f769c762f329dc37c8895/codex-rs/core/src/session/mod.rs#L1735)。**合理推断**：这是对会话语义状态的重放，不是把已死 PTY/进程内存复活；进程恢复需其他专门机制，不能从 transcript resume 推导。

Memory 的可证实机制：

- 读：`MemoriesExtension` 只在 `Feature::MemoryTool && config.memories.use_memories` 时贡献 read-path prompt；dedicated_tools 又独立门控检索工具。[源码证实：extension.rs:45–103、137–160](https://github.com/openai/codex/blob/ad1dbba32db4b0204d2f769c762f329dc37c8895/codex-rs/ext/memories/src/extension.rs#L45)。
- 写：启动 root session 后，在非 ephemeral、feature 开启时调度异步管道；没有 state DB、目录准备失败或 rate limit 检查失败会跳过。phase 1 抽取 eligible rollout；phase 2 consolidated agent 处理已提取材料。[源码证实：start.rs:20–93](https://github.com/openai/codex/blob/ad1dbba32db4b0204d2f769c762f329dc37c8895/codex-rs/memories/write/src/start.rs#L20)、[phase1.rs:50](https://github.com/openai/codex/blob/ad1dbba32db4b0204d2f769c762f329dc37c8895/codex-rs/memories/write/src/phase1.rs#L50)、[phase2.rs:48–184](https://github.com/openai/codex/blob/ad1dbba32db4b0204d2f769c762f329dc37c8895/codex-rs/memories/write/src/phase2.rs#L48)。
- phase 2 有单独受限 config（注释指仅 memory-root 写权限、无网络），并有 job lease/heartbeat/失败状态；这说明“让模型写记忆”本身又是一个需要 Harness 的任务。[源码证实：phase2.rs:310–371](https://github.com/openai/codex/blob/ad1dbba32db4b0204d2f769c762f329dc37c8895/codex-rs/memories/write/src/phase2.rs#L310)、[lease 常量](https://github.com/openai/codex/blob/ad1dbba32db4b0204d2f769c762f329dc37c8895/codex-rs/memories/write/src/lib.rs#L106)。是否在当前稳定版本对普通 CLI 用户启用，本文未做发布对齐，标为尚不明确。

## 6. 基于源码的概念伪代码（不是逐行翻译）

```text
startup(flags):
    config = load_layers_with_provenance(flags)
    model_info = choose_model_and_catalog(config)
    session = new_or_replay_thread(config, model_info)

run_turn(user_input):
    maybe_compact_before_turn()
    record_user_input_and_world_state()
    while not cancelled:
        step = capture_settings_environments_tools_instructions()
        prompt = project_and_normalize(session.history, step)
        stream = model_client.request(prompt)
        for event in stream:
            if tool_call:
                output = await tool_runtime.dispatch_under_policy(event, step)
                record_original_and_budgeted_view(output)
            else:
                record_response_event(event)
        pending = drainable_user_or_agent_inputs()
        if continuation_or_pending:
            maybe_compact_and_rebuild_context()
            continue
        if stop_hook_requests_continuation_with_message:
            record_hook_message()
            continue
        maybe_compact_after_turn()
        break
    flush_or_report_persistence_error()
```

`flush` 位置为概念性生命周期表达，不声称原始 `run_turn` 最后直接调用同名函数；真实 shutdown 在 session handler/storage 负责。

## 7. 可迁移设计与未知项

建议个人项目先复现：有 provenance 的指令快照；原始事件日志与 prompt projection 分离；工具调用/输出成对不变量；有预算的摘要 checkpoint；恢复时重新检查文件/测试状态。暂不需要仿制多种 provider 协议、远程压缩、memory v1/v2 双写、speculative sampling、企业配置或整个 app-server。

未从本次静态阅读证实：当前 stable release 与该开发快照一一对应；服务端实际 prompt cache 策略；远程 compaction 算法；默认 memory 开关与产品 rollout；模型如何决定计划/重试策略；恢复已结束 OS 进程；跨崩溃所有工具 exactly-once。上述均不应以模型自述补全。

## 补充：可用于同任务追踪的精确边界

该开发快照中，`codex exec` 也启动 **in-process app server**，不是旧式直接从 CLI 调 core 的唯一模型。`exec::run_main` → `run_exec_session` → `InProcessAppServerClient::start`（1039）→ `thread/start`（1433）→ `turn/start`（1250）。[源码证实：exec/src/lib.rs:1039](https://github.com/openai/codex/blob/ad1dbba32db4b0204d2f769c762f329dc37c8895/codex-rs/exec/src/lib.rs#L1039)、[1250–1285](https://github.com/openai/codex/blob/ad1dbba32db4b0204d2f769c762f329dc37c8895/codex-rs/exec/src/lib.rs#L1250)、[1433–1459](https://github.com/openai/codex/blob/ad1dbba32db4b0204d2f769c762f329dc37c8895/codex-rs/exec/src/lib.rs#L1433)。这里的 app server 是本地进程内宿主，不能直接写成“所有任务都发送云端运行”。模型 API 才是另一个远程边界。

`app-server/request_processors/turn_processor.rs::turn_start/turn_start_inner` 验证输入、解析 cwd/environment override、合并线程设置并提交 core turn input。[源码证实：169](https://github.com/openai/codex/blob/ad1dbba32db4b0204d2f769c762f329dc37c8895/codex-rs/app-server/src/request_processors/turn_processor.rs#L169)、[645–713](https://github.com/openai/codex/blob/ad1dbba32db4b0204d2f769c762f329dc37c8895/codex-rs/app-server/src/request_processors/turn_processor.rs#L645)。core `session/turn_input.rs::start_if_idle` 进入 `RegularTask`；`tasks/regular.rs::run_turns` 调 `run_turn`，如果终止错误已记录，不会因为 pending input 而机械重启失败 turn。[源码证实：turn_input.rs:671–677](https://github.com/openai/codex/blob/ad1dbba32db4b0204d2f769c762f329dc37c8895/codex-rs/core/src/session/turn_input.rs#L671)、[regular.rs:150–172](https://github.com/openai/codex/blob/ad1dbba32db4b0204d2f769c762f329dc37c8895/codex-rs/core/src/tasks/regular.rs#L150)。

工具事件链更精确地是：

```text
ResponseEvent::OutputItemDone
  -> handle_output_item_done
     -> ToolRouter.build_tool_call
     -> record_completed_response_item (先记 call)
     -> ToolCallRuntime.handle_tool_call (可延迟到 post-model hook 后)
     -> OutputItemResult {needs_follow_up: true, tool_future}
  -> in_flight futures
  -> drain_in_flight
     -> record_annotated_conversation_items
     -> record_prepared_conversation_items
        -> history.record_annotated_items (预算投影)
        -> persist_rollout_items (原件)
```

[源码证实：stream_events_utils.rs:350–404](https://github.com/openai/codex/blob/ad1dbba32db4b0204d2f769c762f329dc37c8895/codex-rs/core/src/stream_events_utils.rs#L350)、[turn.rs:2850–2875](https://github.com/openai/codex/blob/ad1dbba32db4b0204d2f769c762f329dc37c8895/codex-rs/core/src/session/turn.rs#L2850)、[session/mod.rs:4117–4148](https://github.com/openai/codex/blob/ad1dbba32db4b0204d2f769c762f329dc37c8895/codex-rs/core/src/session/mod.rs#L4117)。若 call 已入 history 但在 dispatch 前取消，会合成 aborted response，以便 resume 时仍保持配对。该程序性恢复机制比“模型看见错误后重试”更底层；它修复协议状态，不替模型判断工程修复策略。
