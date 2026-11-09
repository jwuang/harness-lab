# Claude Code：循环、上下文、会话与记忆（源码研究分稿）

研究日期：2026-11-06。研究快照：用户指定的 `jwuang/claude-code-sourcemap@a8a678cb6244e6770e1e421767ff0987a1d95549`，README 与 package/package.json 声明 `2.1.88`。以下统一标为 **【还原源码证实】**：能证明这个快照中存在相应实现，不能单凭此证明官方当前二进制、原始内部仓库结构、构建时 feature 或服务端开关与它一致。本文没有运行模型请求；所有执行链是代码重建。主代理核验当前官方稳定版为 2.1.318；官方 npm registry 的 2.1.88 版本端点与官方 v2.1.88 release 端点返回404，因此此处只能称“仓库声明的2.1.88快照”。已验证仓库内tgz/map及若干核心文件的内部一致性，不能因此认证原始发布真实性。

## 最关键的发现

1. `query()` 是异步事件生成器，内部 `queryLoop()` 是显式状态机。模型产生下一步文本或 `tool_use`，程序控制许可、实际执行、继续条件、预算和终止。`State` 不只是消息数组，还包括工具执行上下文、压缩追踪、恢复次数、Stop Hook 状态和轮数。**“会说继续做”不能替代程序中的状态推进。** [query.ts:181–307](https://github.com/jwuang/claude-code-sourcemap/blob/a8a678cb6244e6770e1e421767ff0987a1d95549/restored-src/src/query.ts#L181)
2. 根级指令先发现并拼成用户上下文；子目录指令可随文件访问延迟附加。程序决定哪些文本送到模型，文本间冲突仍主要由模型解释，而非 JSON 配置式覆盖。CLAUDE.md 包裹在 `user` 的 `<system-reminder>` 消息里，并不因此变成 API 的 system role。[context.ts:155](https://github.com/jwuang/claude-code-sourcemap/blob/a8a678cb6244e6770e1e421767ff0987a1d95549/restored-src/src/context.ts#L155)、[utils/api.ts:449](https://github.com/jwuang/claude-code-sourcemap/blob/a8a678cb6244e6770e1e421767ff0987a1d95549/restored-src/src/utils/api.ts#L449)
3. 压缩不只是“请总结一下”：它生成新边界与摘要、清理文件阅读缓存、重新注入近期文件/计划/已用技能/异步任务信息，并有窗口余量、失败计数与熔断。[compact.ts:299](https://github.com/jwuang/claude-code-sourcemap/blob/a8a678cb6244e6770e1e421767ff0987a1d95549/restored-src/src/services/compact/compact.ts#L299)、[compact.ts:517](https://github.com/jwuang/claude-code-sourcemap/blob/a8a678cb6244e6770e1e421767ff0987a1d95549/restored-src/src/services/compact/compact.ts#L517)、[autoCompact.ts:241](https://github.com/jwuang/claude-code-sourcemap/blob/a8a678cb6244e6770e1e421767ff0987a1d95549/restored-src/src/services/compact/autoCompact.ts#L241)
4. Transcript、压缩摘要、CLAUDE.md、auto memory 是不同对象。前者是会话事件链；摘要是下一请求的工作上下文；CLAUDE.md 是用户维护的项目规范；auto memory 是跨会话的主题文件和索引。它们不能笼统称为同一个“Memory”。[sessionStorage.ts:198](https://github.com/jwuang/claude-code-sourcemap/blob/a8a678cb6244e6770e1e421767ff0987a1d95549/restored-src/src/utils/sessionStorage.ts#L198)、[memdir.ts:199](https://github.com/jwuang/claude-code-sourcemap/blob/a8a678cb6244e6770e1e421767ff0987a1d95549/restored-src/src/memdir/memdir.ts#L199)

## 1. 启动、cwd、配置与模型选择

问题：一次 CLI 启动要把磁盘配置、命令行参数、当前目录与服务连接整合成稳定运行态，并避免尚未确认项目信任时启动有副作用的动作。

- 入口 `main.tsx:585 main()` 设置信号处理等基础行为；`run():884` 用 Commander 建命令树，`preAction:907` 等待 MDM/keychain 预取后调用 `init()`。`entrypoints/init.ts:57` 启用配置、先应用安全环境变量；完整项目环境后续在建立信任后应用。`-p` 分支把 trust 视为显式的非交互授权，不能把它当成所有代码都没有副作用的安全模式。[main.tsx:585](https://github.com/jwuang/claude-code-sourcemap/blob/a8a678cb6244e6770e1e421767ff0987a1d95549/restored-src/src/main.tsx#L585)、[main.tsx:905](https://github.com/jwuang/claude-code-sourcemap/blob/a8a678cb6244e6770e1e421767ff0987a1d95549/restored-src/src/main.tsx#L905)、[init.ts:57](https://github.com/jwuang/claude-code-sourcemap/blob/a8a678cb6244e6770e1e421767ff0987a1d95549/restored-src/src/entrypoints/init.ts#L57)、[main.tsx:1952](https://github.com/jwuang/claude-code-sourcemap/blob/a8a678cb6244e6770e1e421767ff0987a1d95549/restored-src/src/main.tsx#L1952)
- `bootstrap/state.ts:getInitialState` 读取 cwd，尝试 realpath，失败则保留原始目录，统一 NFC；分别保存 originalCwd、projectRoot 与可变 cwd。这里区分原始会话定位与 Shell 当前目录，避免后续 `cd` 让会话存储地址漂移。[bootstrap/state.ts:260](https://github.com/jwuang/claude-code-sourcemap/blob/a8a678cb6244e6770e1e421767ff0987a1d95549/restored-src/src/bootstrap/state.ts#L260)
- 配置文件路径由 `getSettingsFilePathForSource()` 决定；默认合并来源顺序为 user → project → local → flag → policy，插件 allowlist 设置作为最低优先级底层。`settingsMergeCustomizer` 对数组合并去重，普通值按后层覆盖。因 `--setting-sources` 可改变启用集合，应以本次启用来源为准；不能用一张固定顺序图解释所有运行模式。[settings/constants.ts:3](https://github.com/jwuang/claude-code-sourcemap/blob/a8a678cb6244e6770e1e421767ff0987a1d95549/restored-src/src/utils/settings/constants.ts#L3)、[settings.ts:239](https://github.com/jwuang/claude-code-sourcemap/blob/a8a678cb6244e6770e1e421767ff0987a1d95549/restored-src/src/utils/settings/settings.ts#L239)、[settings.ts:527](https://github.com/jwuang/claude-code-sourcemap/blob/a8a678cb6244e6770e1e421767ff0987a1d95549/restored-src/src/utils/settings/settings.ts#L527)、[settings.ts:642](https://github.com/jwuang/claude-code-sourcemap/blob/a8a678cb6244e6770e1e421767ff0987a1d95549/restored-src/src/utils/settings/settings.ts#L642)
- Managed 来源还在内部选择远端配置、系统 MDM、文件、用户注册表来源；存在这种分支只说明依赖关系，不证明本用户有相应服务。[settings.ts:322](https://github.com/jwuang/claude-code-sourcemap/blob/a8a678cb6244e6770e1e421767ff0987a1d95549/restored-src/src/utils/settings/settings.ts#L322)
- 模型选择是会话 override（`/model` 或启动 `--model`）、`ANTHROPIC_MODEL`、settings.model、内置默认；指定模型还经过 availableModels allowlist。默认模型受订阅/提供商分支影响，所以不应写“CLI 永远使用某一个模型”。每轮还会经 `getRuntimeMainLoopModel()` 处理权限模式等输入。[model.ts:51–97](https://github.com/jwuang/claude-code-sourcemap/blob/a8a678cb6244e6770e1e421767ff0987a1d95549/restored-src/src/utils/model/model.ts#L51)、[model.ts:178](https://github.com/jwuang/claude-code-sourcemap/blob/a8a678cb6244e6770e1e421767ff0987a1d95549/restored-src/src/utils/model/model.ts#L178)、[query.ts:570](https://github.com/jwuang/claude-code-sourcemap/blob/a8a678cb6244e6770e1e421767ff0987a1d95549/restored-src/src/query.ts#L570)

状态：bootstrap 单例、AppState、Settings cache、ToolUseContext。错误处理：配置解析收集 validation errors；cwd realpath 失败回退原路径；非法模式参数在启动阶段报错；外部服务是否可用仍需运行时验证。

## 2. 项目指令加载：发现规则与执行强制不同

`getMemoryFiles()` memoize 后加载以下顺序：Managed CLAUDE.md/无条件规则、User CLAUDE.md/规则，再按 filesystem ancestors → originalCwd 加载 `CLAUDE.md`、`.claude/CLAUDE.md`、无条件 `.claude/rules/*.md`，并追加各层 `CLAUDE.local.md`。代码的目录遍历终止条件不将文件系统根目录本身加入 dirs。嵌套 git worktree 有去重分支，避免重复读取主仓库中的 checked-in instructions；本地文件仍可保留。[claudemd.ts:790–934](https://github.com/jwuang/claude-code-sourcemap/blob/a8a678cb6244e6770e1e421767ff0987a1d95549/restored-src/src/utils/claudemd.ts#L790)

`--add-dir` 的指令发现另受 `CLAUDE_CODE_ADDITIONAL_DIRECTORIES_CLAUDE_MD` 控制，不能仅从“目录允许访问”推断“该目录指令已加载”。`--bare` 与显式关闭 CLAUDE.md 也有分支。[claudemd.ts:936](https://github.com/jwuang/claude-code-sourcemap/blob/a8a678cb6244e6770e1e421767ff0987a1d95549/restored-src/src/utils/claudemd.ts#L936)、[context.ts:162](https://github.com/jwuang/claude-code-sourcemap/blob/a8a678cb6244e6770e1e421767ff0987a1d95549/restored-src/src/context.ts#L162)

`processMemoryFile()` 对已处理路径去重、限制 include 深度（MAX_INCLUDE_DEPTH=5）、解析导入并检查外部 include 授权；`.claude/rules` 可以有 paths/glob 条件。规则读取失败通常不让整个 CLI 退出，而是记录错误/跳过。[claudemd.ts:537](https://github.com/jwuang/claude-code-sourcemap/blob/a8a678cb6244e6770e1e421767ff0987a1d95549/restored-src/src/utils/claudemd.ts#L537)、[claudemd.ts:618](https://github.com/jwuang/claude-code-sourcemap/blob/a8a678cb6244e6770e1e421767ff0987a1d95549/restored-src/src/utils/claudemd.ts#L618)、[claudemd.ts:779](https://github.com/jwuang/claude-code-sourcemap/blob/a8a678cb6244e6770e1e421767ff0987a1d95549/restored-src/src/utils/claudemd.ts#L779)

当工具关联到具体文件时，`getNestedMemoryAttachmentsForFile()` 先检查 allowed working path，再加载 Managed/User 条件规则、cwd 到目标文件的嵌套目录指令、根到 cwd 的条件规则。已经 eager 加载的无条件祖先规则不会再次走同一路径。它把结果变成 attachments，由模型解释。[attachments.ts:1777–1842](https://github.com/jwuang/claude-code-sourcemap/blob/a8a678cb6244e6770e1e421767ff0987a1d95549/restored-src/src/utils/attachments.ts#L1777)

`getClaudeMds()` 拼接 `Contents of <path>...`，没有实现“子目录文本覆盖父目录某一字段”的对象合并；`prependUserContext()` 将该文本和日期作为 meta user message 放在历史前。程序强制的是加载顺序、访问边界、去重和格式；“遵循更具体规则”是提示引导及模型解释，不能替代文件写权限。[claudemd.ts:1153](https://github.com/jwuang/claude-code-sourcemap/blob/a8a678cb6244e6770e1e421767ff0987a1d95549/restored-src/src/utils/claudemd.ts#L1153)、[api.ts:449](https://github.com/jwuang/claude-code-sourcemap/blob/a8a678cb6244e6770e1e421767ff0987a1d95549/restored-src/src/utils/api.ts#L449)

```ts
// 原码中的核心形态，省略格式化细节
return [createUserMessage({ content: `<system-reminder>...</system-reminder>`, isMeta: true }), ...messages]
```

适用版本提醒：此快照应研究 CLAUDE.md 路径，不能把官方动态文档里较新版本直接读取 AGENTS.md 的能力倒推回 2.1.88。

## 3. Agent Loop：模型提出意图，状态机决定下一步

交互入口：`screens/REPL.tsx` 收集最新工具池、默认 system prompt、user/system contexts，`buildEffectiveSystemPrompt()` 组合 agent/custom/default 及 append prompt，调用 `query()` 并消费事件。非交互入口使用 `cli/print.ts` 与 `QueryEngine.submitMessage()`，最后同样进入 query。[REPL.tsx:2752–2803](https://github.com/jwuang/claude-code-sourcemap/blob/a8a678cb6244e6770e1e421767ff0987a1d95549/restored-src/src/screens/REPL.tsx#L2752)、[systemPrompt.ts:28](https://github.com/jwuang/claude-code-sourcemap/blob/a8a678cb6244e6770e1e421767ff0987a1d95549/restored-src/src/utils/systemPrompt.ts#L28)、[QueryEngine.ts:209](https://github.com/jwuang/claude-code-sourcemap/blob/a8a678cb6244e6770e1e421767ff0987a1d95549/restored-src/src/QueryEngine.ts#L209)、[QueryEngine.ts:675](https://github.com/jwuang/claude-code-sourcemap/blob/a8a678cb6244e6770e1e421767ff0987a1d95549/restored-src/src/QueryEngine.ts#L675)

每轮核心输入 `QueryParams`：messages、systemPrompt、userContext、systemContext、canUseTool、ToolUseContext、model/fallback、maxTurns 等。`ToolUseContext` 是能力与状态句柄集合，不是模型可直接任意操作的全局对象。`queryLoop.State` 保存跨轮变量；`productionDeps()` 将 model、压缩、UUID 的 I/O 依赖注入，利于用 fake model 测状态机。[query.ts:181–279](https://github.com/jwuang/claude-code-sourcemap/blob/a8a678cb6244e6770e1e421767ff0987a1d95549/restored-src/src/query.ts#L181)、[query/deps.ts:20](https://github.com/jwuang/claude-code-sourcemap/blob/a8a678cb6244e6770e1e421767ff0987a1d95549/restored-src/src/query/deps.ts#L20)

真正续跑信号是流里出现 `tool_use`；代码明确不单靠 stop_reason。模型决定具体工具与参数，执行器拿到 canUseTool 后决定能否执行。无工具请求时默认走结束路径，但 Stop Hook 能注入 blockingErrors 继续一轮，也能阻止继续。maxTurns、abort、上下文硬限、输出截断恢复上限是程序逻辑。[query.ts:551–568](https://github.com/jwuang/claude-code-sourcemap/blob/a8a678cb6244e6770e1e421767ff0987a1d95549/restored-src/src/query.ts#L551)、[query.ts:1262–1305](https://github.com/jwuang/claude-code-sourcemap/blob/a8a678cb6244e6770e1e421767ff0987a1d95549/restored-src/src/query.ts#L1262)、[query.ts:1704–1727](https://github.com/jwuang/claude-code-sourcemap/blob/a8a678cb6244e6770e1e421767ff0987a1d95549/restored-src/src/query.ts#L1704)

```ts
// 原码关键状态推进：工具结果成为下一轮事实输入
const next: State = {
  messages: [...messagesForQuery, ...assistantMessages, ...toolResults],
  toolUseContext: toolUseContextWithQueryTracking,
  // 其余计数与压缩状态略
  transition: { reason: 'next_turn' },
}
state = next
```

以上是源码摘录省略版，符号与完整字段见 [query.ts:1715](https://github.com/jwuang/claude-code-sourcemap/blob/a8a678cb6244e6770e1e421767ff0987a1d95549/restored-src/src/query.ts#L1715)。这不是一个把失败工具调用原样无限重试的 while：工具失败可作为模型可见结果继续，API 和 context 失败另有受限恢复；输出到上限会在恢复次数允许时加入 meta continuation，耗尽后暴露错误；API error 不触发普通 stop-hook 续跑，避免“错误→Hook要求继续→错误”的死循环。[query.ts:1223–1265](https://github.com/jwuang/claude-code-sourcemap/blob/a8a678cb6244e6770e1e421767ff0987a1d95549/restored-src/src/query.ts#L1223)

## 4. Context Engineering：工作视图、协议修复、缓存与压缩

请求不是整个工作目录的转储。它包含 system prompt + systemContext（例如启动 git status 快照）、userContext（指令/日期）、被选择的 messages、工具 schema、模型及输出配置。文件内容通常通过工具结果/attachments进入。`getGitStatus()` memoize 并截断大状态列表，明确这只是启动快照；模型要当前状态需再次调用工具。[context.ts:34–120](https://github.com/jwuang/claude-code-sourcemap/blob/a8a678cb6244e6770e1e421767ff0987a1d95549/restored-src/src/context.ts#L34)、[query.ts:659](https://github.com/jwuang/claude-code-sourcemap/blob/a8a678cb6244e6770e1e421767ff0987a1d95549/restored-src/src/query.ts#L659)

API 层 `queryModelWithStreaming()` 先 normalizeMessagesForAPI，再按模型支持修整 tool-search 字段，`ensureToolResultPairing` 为孤立 tool_use 插入错误结果并去掉孤立 tool_result，减少恢复后的协议错误。构造请求包括 model/messages/system/tools/tool_choice/max_tokens，thinking、beta/context_management 等视配置存在；这些可见请求字段不意味着服务端内部实现公开。[claude.ts:1265–1301](https://github.com/jwuang/claude-code-sourcemap/blob/a8a678cb6244e6770e1e421767ff0987a1d95549/restored-src/src/services/api/claude.ts#L1265)、[claude.ts:1699–1728](https://github.com/jwuang/claude-code-sourcemap/blob/a8a678cb6244e6770e1e421767ff0987a1d95549/restored-src/src/services/api/claude.ts#L1699)

缓存：工具 schema 的会话稳定缓存和 `cache_control` 断点旨在保持重复前缀。`addCacheBreakpoints()` 通常将一个消息级断点放到最后一条，skipCacheWrite 的 fork 放到倒数第二条共享前缀。**这是费用/延迟优化，不是扩大模型可注意的上下文，也不是跨会话记忆。** 能核实的是客户端标记和 API usage；服务端 KV 缓存布局无法由 CLI 源码证实。[utils/api.ts:135](https://github.com/jwuang/claude-code-sourcemap/blob/a8a678cb6244e6770e1e421767ff0987a1d95549/restored-src/src/utils/api.ts#L135)、[claude.ts:3063–3109](https://github.com/jwuang/claude-code-sourcemap/blob/a8a678cb6244e6770e1e421767ff0987a1d95549/restored-src/src/services/api/claude.ts#L3063)

压缩分层：

| 层 | 问题与机制 | 控制/状态/失败 |
|---|---|---|
| Tool result 处理 | 大输出在进入后续请求前可以变换；应查看 execution 分稿的工具结果持久化/预算实现 | 与语义摘要不同，不能把所有截断称为 summarization |
| microcompact | `maybeTimeBasedMicrocompact` 在满足时间/配置条件时清旧工具结果；cached 路径还受 CACHED_MICROCOMPACT、模型支持、main-thread 条件限制 | 不满足条件返回原 messages；不可声称所有用户都默认拥有 cache editing |
| autocompact | effective window = model window − min(model max output, 20000)，触发阈值再留 13000 token；不是固定“剩10%” | 程序决定是否触发，模型生成摘要；连续3次失败熔断，成功清计数 |
| postcompact rebuild | boundary + summary + 可保留 messages + attachments + hookResults；补近期文件/计划/技能/异步任务等 | 清 readFileState、nested-memory loaded set；近期文件按 timestamp 选择，默认最多5个，每文件5000 token预算 |

来源：[microCompact.ts:253–292](https://github.com/jwuang/claude-code-sourcemap/blob/a8a678cb6244e6770e1e421767ff0987a1d95549/restored-src/src/services/compact/microCompact.ts#L253)、[autoCompact.ts:28–90](https://github.com/jwuang/claude-code-sourcemap/blob/a8a678cb6244e6770e1e421767ff0987a1d95549/restored-src/src/services/compact/autoCompact.ts#L28)、[autoCompact.ts:241–349](https://github.com/jwuang/claude-code-sourcemap/blob/a8a678cb6244e6770e1e421767ff0987a1d95549/restored-src/src/services/compact/autoCompact.ts#L241)、[compact.ts:122](https://github.com/jwuang/claude-code-sourcemap/blob/a8a678cb6244e6770e1e421767ff0987a1d95549/restored-src/src/services/compact/compact.ts#L122)、[compact.ts:330](https://github.com/jwuang/claude-code-sourcemap/blob/a8a678cb6244e6770e1e421767ff0987a1d95549/restored-src/src/services/compact/compact.ts#L330)、[compact.ts:517](https://github.com/jwuang/claude-code-sourcemap/blob/a8a678cb6244e6770e1e421767ff0987a1d95549/restored-src/src/services/compact/compact.ts#L517)、[compact.ts:1415](https://github.com/jwuang/claude-code-sourcemap/blob/a8a678cb6244e6770e1e421767ff0987a1d95549/restored-src/src/services/compact/compact.ts#L1415)。实际触发还受 disable/env/querySource/feature 等分支影响。

```ts
// 原码：压缩后的视图不仅是一段 summary
return [result.boundaryMarker, ...result.summaryMessages,
        ...(result.messagesToKeep ?? []), ...result.attachments, ...result.hookResults]
```

设计取舍【合理推断】：摘要会丢精度，近期文件重读可重建局部工作集；保留确定性的结构状态比只靠自然语言总结稳健。替代解释是重新注入主要为体验/费用优化；代码本身不能证明它在所有任务上优于别的策略。

## 5. 会话与 Memory：恢复的是记录与部分状态，不是活进程

Transcript：`~/.claude/projects/<project>/<session-id>.jsonl`（配置目录可以改），包含 user/assistant/attachment/system。progress 属于临时UI态，不作为持久 transcript 消息链；`recordTranscript()` 以 UUID 去重并维护 parentUuid。compact boundary 可切断恢复时采用的活动链，老 JSONL 行未必物理删除；因此磁盘记录大小不等于下次请求上下文大小。[sessionStorage.ts:130–155](https://github.com/jwuang/claude-code-sourcemap/blob/a8a678cb6244e6770e1e421767ff0987a1d95549/restored-src/src/utils/sessionStorage.ts#L130)、[sessionStorage.ts:198](https://github.com/jwuang/claude-code-sourcemap/blob/a8a678cb6244e6770e1e421767ff0987a1d95549/restored-src/src/utils/sessionStorage.ts#L198)、[sessionStorage.ts:1400–1448](https://github.com/jwuang/claude-code-sourcemap/blob/a8a678cb6244e6770e1e421767ff0987a1d95549/restored-src/src/utils/sessionStorage.ts#L1400)

写入是每文件队列，100ms 定时 drain，以 append JSONL 持久化并在 cleanup flush；关闭 session persistence 等条件会跳过。UUID 去重是记录层防重复，不等价外部 shell command 的 exactly-once。进程在副作用执行后、日志完成前崩溃仍存在不确定区间。[sessionStorage.ts:549–568](https://github.com/jwuang/claude-code-sourcemap/blob/a8a678cb6244e6770e1e421767ff0987a1d95549/restored-src/src/utils/sessionStorage.ts#L549)、[sessionStorage.ts:618–677](https://github.com/jwuang/claude-code-sourcemap/blob/a8a678cb6244e6770e1e421767ff0987a1d95549/restored-src/src/utils/sessionStorage.ts#L618)、[sessionStorage.ts:950](https://github.com/jwuang/claude-code-sourcemap/blob/a8a678cb6244e6770e1e421767ff0987a1d95549/restored-src/src/utils/sessionStorage.ts#L950)

Resume：`processResumedConversation()` 恢复/复用 session ID、成本和元数据、工作树位置；恢复 messages，并在相应分支恢复 file history/Todo/context-collapse 结构。fork 会有新 session ID。没有证据表明仅靠 transcript 就能恢复旧 Shell PID、JS Promise 或所有 MCP 活连接；这些要重新连接/重新观察。恢复协议会修复未配对 tool call，不能把它解释为“必然重新执行该副作用”。[sessionRestore.ts:99](https://github.com/jwuang/claude-code-sourcemap/blob/a8a678cb6244e6770e1e421767ff0987a1d95549/restored-src/src/utils/sessionRestore.ts#L99)、[sessionRestore.ts:409–500](https://github.com/jwuang/claude-code-sourcemap/blob/a8a678cb6244e6770e1e421767ff0987a1d95549/restored-src/src/utils/sessionRestore.ts#L409)、[claude.ts:1298](https://github.com/jwuang/claude-code-sourcemap/blob/a8a678cb6244e6770e1e421767ff0987a1d95549/restored-src/src/services/api/claude.ts#L1298)

Auto memory：`isAutoMemoryEnabled()` 在该快照正常本地路径默认 true，但 disable env、bare/simple、无持久存储的 remote 和 settings 可覆盖；文件目录通常是 `~/.claude/projects/<sanitized-git-root>/memory/`，可信配置可改。`MEMORY.md` 是简短索引，主题另存文件，加载入口限200行和名为 MAX_ENTRYPOINT_BYTES=25000 的限制。实现实际用 JS string.length，而非 UTF-8 Buffer.byteLength，中文场景不要将其精确描述为25000 UTF-8字节。[paths.ts:21–54](https://github.com/jwuang/claude-code-sourcemap/blob/a8a678cb6244e6770e1e421767ff0987a1d95549/restored-src/src/memdir/paths.ts#L21)、[paths.ts:210–235](https://github.com/jwuang/claude-code-sourcemap/blob/a8a678cb6244e6770e1e421767ff0987a1d95549/restored-src/src/memdir/paths.ts#L210)、[memdir.ts:34–97](https://github.com/jwuang/claude-code-sourcemap/blob/a8a678cb6244e6770e1e421767ff0987a1d95549/restored-src/src/memdir/memdir.ts#L34)

内容更新的基础机制是 system prompt 告诉模型通过文件工具写主题文件并更新索引、淘汰错误记忆；程序控制加载位置和预算，模型决定值得保存的内容。另有 background extract feature + rollout gate，不能因文件存在就宣称后台记忆抽取对全部用户启用。还存在关闭索引注入并改用 relevant-memory attachments 的 rollout 分支。[memdir.ts:199–245](https://github.com/jwuang/claude-code-sourcemap/blob/a8a678cb6244e6770e1e421767ff0987a1d95549/restored-src/src/memdir/memdir.ts#L199)、[paths.ts:57–76](https://github.com/jwuang/claude-code-sourcemap/blob/a8a678cb6244e6770e1e421767ff0987a1d95549/restored-src/src/memdir/paths.ts#L57)、[claudemd.ts:1136–1150](https://github.com/jwuang/claude-code-sourcemap/blob/a8a678cb6244e6770e1e421767ff0987a1d95549/restored-src/src/utils/claudemd.ts#L1136)

项目指令、auto memory 与会话摘要都可能过时或携带错误内容；恢复后应重新验证文件、测试和进程状态。“记住测试上次通过”不等价测试当前通过。

## 6. 给完整任务追踪使用的调用链和图

可读入口：`main.main → main.run/preAction/init → REPL submit flow（或 QueryEngine.submitMessage）→ getSystemPrompt/getUserContext/getSystemContext → buildEffectiveSystemPrompt → query → queryLoop → deps.callModel=queryModelWithStreaming → StreamingToolExecutor/常规执行器 → tool_result → 下一轮 → recordTranscript`。执行器和权限内部细节由 execution 分稿补齐。

```mermaid
sequenceDiagram
 participant U as 用户
 participant C as CLI/REPL
 participant X as Context builder
 participant Q as queryLoop
 participant M as 模型服务
 participant T as 工具/权限层
 participant S as JSONL与文件状态
 U->>C: 修复函数、补测试、运行测试、解释
 C->>X: 加载cwd/配置/指令/历史
 X-->>Q: systemPrompt + userContext + Message[]
 loop 直到无工具请求且无Hook续跑
   Q->>Q: 预算检查/必要时压缩
   Q->>M: 规范化请求与工具schema
   M-->>Q: text / tool_use
   Q->>T: 工具请求 + canUseTool
   T-->>Q: tool_result / denied / error
   Q->>S: 事件由消费端记录到会话
 end
 Q-->>C: 结束事件
 C-->>U: 解释修改和测试结果
```

这是【基于还原源码的概念时序】，不是实测 trace。具体工具选择、读哪些文件、第一次测试是否失败，只有运行后才能填入。

```python
# 概念抽象，Python表达，非Claude内部原函数
state = load_session_or_new()
while True:
    view = build_context(state, instructions, attachments)
    view = compact_if_needed(view, budget, failure_counter)
    reply = stream_model(normalize_and_repair(view), tools)
    calls = observed_tool_use_blocks(reply)
    persist_message_events(reply)
    if calls:
        results = execute_under_permissions(calls)
        state.messages += reply.messages + results
        persist_message_events(results)
        enforce_abort_and_turn_budget()
        continue
    stop = run_stop_hooks(reply)
    if stop.blocking_feedback:
        state.messages += stop.blocking_feedback
        continue
    break
```

真实实现还包含流式工具执行、fallback、输出长度恢复、权限模式、队列与feature gates；此伪代码没有保证模型计划正确或所有写入原子性。

## 7. 可迁移机制与未确认边界

最值得先学：① QueryParams/State/I/O deps 分离，让 fake model 能测到真实循环；② 指令加载与路径权限分离，目录规则只改变模型输入；③ 追加事件日志 + 请求活动视图分离，压缩不必抹掉审计记录；④ 压缩后重新注入少量确定性状态（当前计划、未结束任务、近期文件路径）；⑤ 记忆索引 + 按需主题文件，先避免全量注入。

未确认：第三方还原树与官方特定发行物的逐文件一致性；各 feature 的构建值及本账户 rollout；服务端 cache、prompt处理和模型训练；真实运行中的 token成本与恢复稳定性；Windows与WSL2差异需由执行模块和实际平台实验补齐。源文件里的内部服务注释只是作者描述，不能据此宣称观察到私有系统。
