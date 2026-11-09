# Claude Code 2.1.88：Execution、权限、扩展与任务编排证据笔记

研究日期：2026-11-06。研究对象：用户指定 `jwuang/claude-code-sourcemap`，固定 commit `a8a678cb6244e6770e1e421767ff0987a1d95549`；入口 `restored-src/src/`。本笔记所有“源码证实”均限定为**非官方还原源码证实（R）**：能证明这个快照中的程序设计，不能单独证明它与 Anthropic 官方 2.1.88 发布二进制完全一致，更不能证明当前发布版本仍保持相同行为。没有执行该仓库脚本、CLI 或模型调用；不存在运行实验结论。主研究者补充核验：研究时官方稳定发布为 2.1.318，历史 npm 2.1.88 metadata 和官方 GitHub release tag 查询均 404；只能核验仓库内 tgz/map/所选 sourcesContent 的内部一致性，无法独立认证其历史官方发行真实性。

## 1. 最重要的控制边界

模型输出的是 `tool_use(name,input,id)` 请求，不是直接执行权。程序提供工具集合、输入 schema、值校验、权限决策、执行调度和结果序列化；操作系统/外部服务最终执行副作用。主路径是：

`tools.getAllBaseTools → runToolUse → checkPermissionsAndCallTool → schema/validateInput → PreToolUse → resolveHookPermissionDecision/canUseTool → tool.call → PostToolUse 或 PostToolUseFailure → tool_result`。

R：[工具集合 `getAllBaseTools`, tools.ts:193](https://github.com/jwuang/claude-code-sourcemap/blob/a8a678cb6244e6770e1e421767ff0987a1d95549/restored-src/src/tools.ts#L193)、[`runToolUse`, toolExecution.ts:337](https://github.com/jwuang/claude-code-sourcemap/blob/a8a678cb6244e6770e1e421767ff0987a1d95549/restored-src/src/services/tools/toolExecution.ts#L337)、[`checkPermissionsAndCallTool`:599](https://github.com/jwuang/claude-code-sourcemap/blob/a8a678cb6244e6770e1e421767ff0987a1d95549/restored-src/src/services/tools/toolExecution.ts#L599)、[`tool.call`:1207](https://github.com/jwuang/claude-code-sourcemap/blob/a8a678cb6244e6770e1e421767ff0987a1d95549/restored-src/src/services/tools/toolExecution.ts#L1207)。

| 环节 | 输入→输出；控制者 | 状态与失败处理 |
|---|---|---|
| 工具定义 | `Tool` 定义 schema、`validateInput`、`checkPermissions`、`call`、结果映射；程序控制 | `ToolUseContext` 提供文件读缓存、权限/AppState、AbortController、会话消息、MCP clients。schema 不合法时生成同一 `tool_use_id` 的错误结果，不执行工具 |
| 工具选择 | 模型根据当前工具描述选择调用；用户配置/feature gate 控制工具是否进入集合 | `tools.ts` 中有内部用户、编译 feature 与运行时配置分支；存在类文件不等于公开发行版默认开放 |
| 执行 | 执行器根据参数再次校验与授权；不能只信模型解释 | `tool.call` 抛出异常走错误结果与 Failure hooks；模型看到错误后可能改变策略，但是否修复不是程序保证 |

R：[`Tool` 接口:362–557](https://github.com/jwuang/claude-code-sourcemap/blob/a8a678cb6244e6770e1e421767ff0987a1d95549/restored-src/src/Tool.ts#L362)、[`ToolUseContext`:158](https://github.com/jwuang/claude-code-sourcemap/blob/a8a678cb6244e6770e1e421767ff0987a1d95549/restored-src/src/Tool.ts#L158)、[schema 错误回填:615–734](https://github.com/jwuang/claude-code-sourcemap/blob/a8a678cb6244e6770e1e421767ff0987a1d95549/restored-src/src/services/tools/toolExecution.ts#L615)、[失败 hooks:1696](https://github.com/jwuang/claude-code-sourcemap/blob/a8a678cb6244e6770e1e421767ff0987a1d95549/restored-src/src/services/tools/toolExecution.ts#L1696)。

## 2. Execution 不止是 subprocess

### 2.1 并行由工具语义决定

两条执行路径分别是批量 `runTools` 和流式 `StreamingToolExecutor`，均以工具自身的 `isConcurrencySafe(input)` 判断是否允许并行。流式执行器维护 queued/executing/completed 状态；非并发工具构成顺序屏障，不能让后面的写操作越过它。关键代码：

```ts
return executingTools.length === 0 ||
  (isConcurrencySafe && executingTools.every(t => t.isConcurrencySafe))
```

这是程序强制的调度规则，不是“请不要同时改文件”的提示。MCP 工具的此属性来自服务器提供的 `readOnlyHint`，因此不能将它当作对远端无副作用的证明。

R：[`canExecuteTool`/`processQueue`:129–150](https://github.com/jwuang/claude-code-sourcemap/blob/a8a678cb6244e6770e1e421767ff0987a1d95549/restored-src/src/services/tools/StreamingToolExecutor.ts#L129)、[`partitionToolCalls`:91](https://github.com/jwuang/claude-code-sourcemap/blob/a8a678cb6244e6770e1e421767ff0987a1d95549/restored-src/src/services/tools/toolOrchestration.ts#L91)、[MCP `readOnlyHint`:1795](https://github.com/jwuang/claude-code-sourcemap/blob/a8a678cb6244e6770e1e421767ff0987a1d95549/restored-src/src/services/mcp/client.ts#L1795)。

### 2.2 Shell、文件编辑、搜索具有不同合同

- **Bash**：`BashTool.call → exec → shell provider → spawn`，输入含 command/timeout/run_in_background；返回 stdout、错误/退出状态、后台 task id 和输出文件引用。需要 sandbox 的命令在 spawn 之前经 `wrapWithSandbox`。超时不一律代表 kill：符合条件的命令可以转后台；用户 Ctrl+B、显式后台请求和自动转后台存在不同路径。R：[`BashTool.call`:624](https://github.com/jwuang/claude-code-sourcemap/blob/a8a678cb6244e6770e1e421767ff0987a1d95549/restored-src/src/tools/BashTool/BashTool.tsx#L624)、[`exec`:181、sandbox:259、spawn:316](https://github.com/jwuang/claude-code-sourcemap/blob/a8a678cb6244e6770e1e421767ff0987a1d95549/restored-src/src/utils/Shell.ts#L181)、[后台转换:903–999](https://github.com/jwuang/claude-code-sourcemap/blob/a8a678cb6244e6770e1e421767ff0987a1d95549/restored-src/src/tools/BashTool/BashTool.tsx#L903)。
- **FileEdit**：已有文件必须先充分读取；`readFileState` 记录内容与 timestamp。验证阶段拒绝未读、部分视图或已经改变的文件；执行阶段读取磁盘后再次检查，减少审批等待期间被用户/linter 修改导致的覆盖。Windows mtime 变化时，完整读取的内容相同可放行，避免云同步/杀毒软件只改时间戳造成误报。它还检查 old_string 是否存在且唯一。R：[`validateInput`:275–337](https://github.com/jwuang/claude-code-sourcemap/blob/a8a678cb6244e6770e1e421767ff0987a1d95549/restored-src/src/tools/FileEditTool/FileEditTool.ts#L275)、[`call` 再校验:441–468](https://github.com/jwuang/claude-code-sourcemap/blob/a8a678cb6244e6770e1e421767ff0987a1d95549/restored-src/src/tools/FileEditTool/FileEditTool.ts#L441)。这是乐观并发防护，不能宣称提供跨进程文件事务。
- **Grep**：结构化参数传给 `ripGrep`，带输出模式/数量限制；超时异常向统一执行器传播。它是特定搜索协议，不等于将所有输出塞进 prompt。R：[`GrepTool.call`:310，超时说明:437](https://github.com/jwuang/claude-code-sourcemap/blob/a8a678cb6244e6770e1e421767ff0987a1d95549/restored-src/src/tools/GrepTool/GrepTool.ts#L310)。

### 2.3 大输出采用引用，而非只丢弃

`processToolResultBlock` 将工具数据映射为 API 块；超过阈值的文本写入 session 的 `tool-results`，回填预览和路径。`persistToolResult` 用 tool_use_id 作文件标识，`writeFile(... flag:'wx')` 避免同一结果在上下文重复处理时重写；默认预览常量是 2000，代码的字符/bytes 命名不应泛化成精确 token 预算。保存失败时，当前路径返回原结果而不是假装已保存。替换状态 `ContentReplacementState = {seenIds, replacements}` 跨轮保持已做出的替换，避免同一历史在每轮换形导致缓存前缀失效。

R：[`persistToolResult`:137–185](https://github.com/jwuang/claude-code-sourcemap/blob/a8a678cb6244e6770e1e421767ff0987a1d95549/restored-src/src/utils/toolResultStorage.ts#L137)、[`processToolResultBlock`:205](https://github.com/jwuang/claude-code-sourcemap/blob/a8a678cb6244e6770e1e421767ff0987a1d95549/restored-src/src/utils/toolResultStorage.ts#L205)、[保存失败 fallback:315](https://github.com/jwuang/claude-code-sourcemap/blob/a8a678cb6244e6770e1e421767ff0987a1d95549/restored-src/src/utils/toolResultStorage.ts#L315)、[replacement state:369–410](https://github.com/jwuang/claude-code-sourcemap/blob/a8a678cb6244e6770e1e421767ff0987a1d95549/restored-src/src/utils/toolResultStorage.ts#L369)。

## 3. 权限判断与 OS sandbox 是不同的边界

**权限系统问“这次调用可不可以发起”；sandbox 限制“进程实际还能访问什么”。** `hasPermissionsToUseToolInner` 读取最新 `AppState.toolPermissionContext`，先检查整工具 deny/ask，再调用工具专属检查处理具体命令/路径；显式内容 ask、deny、敏感路径 safety check 在 bypass 模式判断之前。没有明确结论的 passthrough 转为 ask。沙箱自动允许 Bash 的例外仅对真正将使用沙箱的命令适用，excluded command/禁用 sandbox 不能借这条路径跳过 ask。

R：[`hasPermissionsToUseToolInner`:1158–1320](https://github.com/jwuang/claude-code-sourcemap/blob/a8a678cb6244e6770e1e421767ff0987a1d95549/restored-src/src/utils/permissions/permissions.ts#L1158)、[先于 bypass 的 content ask/safety:1238–1281](https://github.com/jwuang/claude-code-sourcemap/blob/a8a678cb6244e6770e1e421767ff0987a1d95549/restored-src/src/utils/permissions/permissions.ts#L1238)。

PreToolUse hook 的 allow 也不是任意覆盖规则：`checkRuleBasedPermissions` 专门保留 deny、具体 ask 和敏感路径规则。权限状态来源是配置与用户/管理策略；模型最多提出请求和解释理由。某些 auto/classifier 路径会做额外模型判断，但其结果仍通过程序决策接口，不能把它解释成 OS 隔离。

R：[`checkRuleBasedPermissions`:1071–1155](https://github.com/jwuang/claude-code-sourcemap/blob/a8a678cb6244e6770e1e421767ff0987a1d95549/restored-src/src/utils/permissions/permissions.ts#L1071)、[分类器与权限调用:917–945](https://github.com/jwuang/claude-code-sourcemap/blob/a8a678cb6244e6770e1e421767ff0987a1d95549/restored-src/src/services/tools/toolExecution.ts#L917)。

**平台适用性：**本快照的 adapter 委托 `BaseSandboxManager`，只在平台支持、依赖齐备、enabledPlatforms 允许且配置 enabled 时开启。代码注释和错误提示明确 macOS/Linux/WSL2，WSL1 不支持；Linux/WSL 依赖检查提示 bubblewrap/socat。Windows 11 原生与 WSL2 不能视为同一运行环境：本 sandbox 路径不支持原生 Windows；WSL2 是 Linux 进程环境。原生 Windows 的 shell/hook 另有 Git Bash、PowerShell 路径；PowerShellTool 对外部用户还受 `CLAUDE_CODE_USE_POWERSHELL_TOOL` opt-in 控制，不能仅因源码文件存在就说默认启用。

R：[支持与开启判断:488–548](https://github.com/jwuang/claude-code-sourcemap/blob/a8a678cb6244e6770e1e421767ff0987a1d95549/restored-src/src/utils/sandbox/sandbox-adapter.ts#L488)、[依赖错误说明:563–588](https://github.com/jwuang/claude-code-sourcemap/blob/a8a678cb6244e6770e1e421767ff0987a1d95549/restored-src/src/utils/sandbox/sandbox-adapter.ts#L563)、[`isPowerShellToolEnabled`:8–21](https://github.com/jwuang/claude-code-sourcemap/blob/a8a678cb6244e6770e1e421767ff0987a1d95549/restored-src/src/utils/shell/shellToolUtils.ts#L8)。

**隔离范围不要外推：**Bash 在 `Shell.exec` 走 sandbox wrapper；command hook 在 `execCommandHook` 直接 `spawn`（Windows Bash hooks 指定 Git Bash），MCP 又可走 stdio 或远端 HTTP。因而“启用 Bash sandbox”不能推出所有 hooks、MCP 服务或整个 CLI 进程都被相同规则隔离；这些需要各自部署边界。R：[hook spawn:938–995](https://github.com/jwuang/claude-code-sourcemap/blob/a8a678cb6244e6770e1e421767ff0987a1d95549/restored-src/src/utils/hooks.ts#L938)、[MCP transport:595起](https://github.com/jwuang/claude-code-sourcemap/blob/a8a678cb6244e6770e1e421767ff0987a1d95549/restored-src/src/services/mcp/client.ts#L595)。这是一项从不同执行路径得到的**合理推断**，不是已运行的逃逸实验。

## 4. 扩展机制扩展的层不同

| 机制 | 输入与输出、触发/控制者 | 加载与状态、失败边界 |
|---|---|---|
| Skill | Markdown/frontmatter → prompt command；用户 slash 或模型 Skill 工具触发，内容引导模型 | managed/user/project/add-dir `.claude/skills/*/SKILL.md`；legacy commands 同时加载。`disableModelInvocation`、userInvocable、allowed-tools、context:fork 等字段改变暴露/执行方式 |
| Slash command | 名称+参数 → 本地命令或 prompt expansion | prompt command 可复用 Skill 路径；不应把所有 slash command 都当作工具或独立 Agent |
| MCP | tools/list schema → 内部 Tool 适配器；模型选择 tool，程序授权与远端/stdio 客户端执行 | 连接池、超时、认证/elicitation、session-expired 重连；结果回普通 tool_result。工具描述/annotations 来自服务器，是外部输入 |
| Hooks | 生命周期事件+JSON 输入 → command/prompt/agent/http hook 输出；程序固定节点触发 | 可阻止、修改输入、追加上下文或提供权限建议；hook 有超时/abort。PreToolUse exit 2 阻止执行，其他事件规则不同，不能把 exit 2 一概等同 stop |
| Plugin | 一组 skills/commands/agents/hooks/MCP 等的分发与配置容器 | loadAllPluginsCacheOnly 启动读取缓存；按 enabled 集合激活。hook 注册先准备新集合后 clear/register，避免刷新间隙丢 hook |

R：[`getSkillDirCommands`:638–787](https://github.com/jwuang/claude-code-sourcemap/blob/a8a678cb6244e6770e1e421767ff0987a1d95549/restored-src/src/skills/loadSkillsDir.ts#L638)、[frontmatter 解析:185](https://github.com/jwuang/claude-code-sourcemap/blob/a8a678cb6244e6770e1e421767ff0987a1d95549/restored-src/src/skills/loadSkillsDir.ts#L185)、[`SkillTool.call` fork/inline:580–649](https://github.com/jwuang/claude-code-sourcemap/blob/a8a678cb6244e6770e1e421767ff0987a1d95549/restored-src/src/tools/SkillTool/SkillTool.ts#L580)、[`fetchToolsForClient`:1743–1830](https://github.com/jwuang/claude-code-sourcemap/blob/a8a678cb6244e6770e1e421767ff0987a1d95549/restored-src/src/services/mcp/client.ts#L1743)、[Hook 事件规则:26–60](https://github.com/jwuang/claude-code-sourcemap/blob/a8a678cb6244e6770e1e421767ff0987a1d95549/restored-src/src/utils/hooks/hooksConfigManager.ts#L26)、[`executeHooks`:1952、并发与独立超时:2142](https://github.com/jwuang/claude-code-sourcemap/blob/a8a678cb6244e6770e1e421767ff0987a1d95549/restored-src/src/utils/hooks.ts#L1952)、[插件集合:3137](https://github.com/jwuang/claude-code-sourcemap/blob/a8a678cb6244e6770e1e421767ff0987a1d95549/restored-src/src/utils/plugins/pluginLoader.ts#L3137)、[hook 原子替换:141](https://github.com/jwuang/claude-code-sourcemap/blob/a8a678cb6244e6770e1e421767ff0987a1d95549/restored-src/src/utils/plugins/loadPluginHooks.ts#L141)。

**未知项：**编译时 `feature(...)`、内部 USER_TYPE 与远端 feature 配置无法仅由还原源确定实际可用范围。MCP_SKILLS、COORDINATOR_MODE、KAIROS、EXPERIMENTAL_SKILL_SEARCH 等不能作为普通用户默认功能。R：[tools.ts 条件导入:15–151](https://github.com/jwuang/claude-code-sourcemap/blob/a8a678cb6244e6770e1e421767ff0987a1d95549/restored-src/src/tools.ts#L15)。

## 5. 子 Agent 是复用 Loop 加独立上下文，不是多写一段提示词

`AgentTool.call` 选择 agent definition、model、tools、权限与后台模式，再进入 `runAgent`。后者 `createSubagentContext` 分配 agentId、messages、文件读缓存、abortController、工具集与状态访问；同步和后台 agent 对共享 AppState/取消控制的策略不同。`runAgent` 调用同一 `query(...)` 并传 maxTurns，维护 sidechain transcript 与 agent metadata（包括可选 worktreePath）。所以主 agent 可以只收到结果摘要/任务句柄，同时子任务保留独立历史。

R：[`AgentTool.call`:239起](https://github.com/jwuang/claude-code-sourcemap/blob/a8a678cb6244e6770e1e421767ff0987a1d95549/restored-src/src/tools/AgentTool/AgentTool.tsx#L239)、[`runAgent` options/context:660–714](https://github.com/jwuang/claude-code-sourcemap/blob/a8a678cb6244e6770e1e421767ff0987a1d95549/restored-src/src/tools/AgentTool/runAgent.ts#L660)、[transcript/query:731–804](https://github.com/jwuang/claude-code-sourcemap/blob/a8a678cb6244e6770e1e421767ff0987a1d95549/restored-src/src/tools/AgentTool/runAgent.ts#L731)。

后台任务不是一句“稍后回来”的自然语言。`TaskStateBase` 有 id/type/status/start/end/outputFile/outputOffset/notified；status 是 pending/running/completed/failed/killed。Shell task 注册 cleanup，异步拿到退出结果后更新状态并入队通知；从前台转后台是在原任务上改状态，不重新 spawn 以避免重复执行/通知。子 agent 退出的 finally 清理自己的 MCP clients/session hooks/文件缓存，并清理归属它的 shell task。

R：[`TaskStatus`/`TaskStateBase`:15–57](https://github.com/jwuang/claude-code-sourcemap/blob/a8a678cb6244e6770e1e421767ff0987a1d95549/restored-src/src/Task.ts#L15)、[`spawnShellTask`:180–250](https://github.com/jwuang/claude-code-sourcemap/blob/a8a678cb6244e6770e1e421767ff0987a1d95549/restored-src/src/tasks/LocalShellTask/LocalShellTask.tsx#L180)、[原位转后台:413–475](https://github.com/jwuang/claude-code-sourcemap/blob/a8a678cb6244e6770e1e421767ff0987a1d95549/restored-src/src/tasks/LocalShellTask/LocalShellTask.tsx#L413)、[`runAgent` finally:815](https://github.com/jwuang/claude-code-sourcemap/blob/a8a678cb6244e6770e1e421767ff0987a1d95549/restored-src/src/tools/AgentTool/runAgent.ts#L815)、[`killShellTasksForAgent`:48](https://github.com/jwuang/claude-code-sourcemap/blob/a8a678cb6244e6770e1e421767ff0987a1d95549/restored-src/src/tasks/LocalShellTask/killShellTasks.ts#L48)。

恢复后台 agent 是**读取 transcript/metadata 再启动 query**，不是还原原来的进程栈或任意 shell 的内存。`resumeAgentBackground` 缺 transcript 会报错，恢复 worktree 路径及内容替换状态；不能从中推出重启 CLI 后所有后台进程仍活着。R：[`resumeAgentBackground`:42–96](https://github.com/jwuang/claude-code-sourcemap/blob/a8a678cb6244e6770e1e421767ff0987a1d95549/restored-src/src/tools/AgentTool/resumeAgent.ts#L42)。

## 6. 可靠性、重复执行与观察界限

- **错误作为下一轮输入**：校验/权限拒绝/工具异常转换成带 call id 的 error result。`StreamingToolExecutor` 中 Bash 错误会 abort sibling controller，使依赖命令停止；Read/WebFetch 的独立错误不取消所有其他工具。sibling controller 不直接 abort 父 query，因此后续模型可能修复。用户取消权限对话的 abort 则需向父 query 传播，以避免拒绝后模型继续。R：[sibling controller:45–48](https://github.com/jwuang/claude-code-sourcemap/blob/a8a678cb6244e6770e1e421767ff0987a1d95549/restored-src/src/services/tools/StreamingToolExecutor.ts#L45)、[取消传播:294–315](https://github.com/jwuang/claude-code-sourcemap/blob/a8a678cb6244e6770e1e421767ff0987a1d95549/restored-src/src/services/tools/StreamingToolExecutor.ts#L294)、[仅 Bash 错误取消 siblings:347–364](https://github.com/jwuang/claude-code-sourcemap/blob/a8a678cb6244e6770e1e421767ff0987a1d95549/restored-src/src/services/tools/StreamingToolExecutor.ts#L347)。
- **重试是分层的**：MCP session expired 会在限定次数内重建连接后重试；URL elicitation 又是另一条受限 retry。不能推导任意工具错误都程序自动重试，更不能推导远端副作用 exactly-once。一般 shell 命令在进程崩溃前已经发生的效果不自动回滚。R：[MCP retry:1860–1928](https://github.com/jwuang/claude-code-sourcemap/blob/a8a678cb6244e6770e1e421767ff0987a1d95549/restored-src/src/services/mcp/client.ts#L1860)、[`callMCPToolWithUrlElicitationRetry`:2813](https://github.com/jwuang/claude-code-sourcemap/blob/a8a678cb6244e6770e1e421767ff0987a1d95549/restored-src/src/services/mcp/client.ts#L2813)。
- **可观测性**：debug 模式及过滤、`--debug-file`、默认 session debug 路径、tool spans、permission decision events、MCP 连接日志、sidechain transcripts 和任务输出文件可以解释程序走了哪些分支。`debug.ts` 说明外部用户并非默认始终写 debug 日志；路径是 `<Claude config home>/debug/<sessionId>.txt`。R：[`isDebugMode`/过滤:42–97](https://github.com/jwuang/claude-code-sourcemap/blob/a8a678cb6244e6770e1e421767ff0987a1d95549/restored-src/src/utils/debug.ts#L42)、[是否写日志:109](https://github.com/jwuang/claude-code-sourcemap/blob/a8a678cb6244e6770e1e421767ff0987a1d95549/restored-src/src/utils/debug.ts#L109)、[日志路径:229–235](https://github.com/jwuang/claude-code-sourcemap/blob/a8a678cb6244e6770e1e421767ff0987a1d95549/restored-src/src/utils/debug.ts#L229)、[tool span/decision:908–959](https://github.com/jwuang/claude-code-sourcemap/blob/a8a678cb6244e6770e1e421767ff0987a1d95549/restored-src/src/services/tools/toolExecution.ts#L908)。
- **不可外部确认**：模型为何选此工具的私有推理、实际服务端 cache 命中机制、服务端路由/策略、外部 MCP 内部执行和事务边界；还原版中的内部遥测代码也不证明普通账户可读取该遥测。

## 7. 给同一修复任务的执行链重建（概念伪代码）

以下是对上面可读源码的抽象，非可直接运行程序，也不是实测 transcript。假设模型已经提出 Read/Edit/Bash 请求：

```python
async def execute_tool_request(call, context):
    tool = lookup_exposed_tool(call.name)
    args = validate_schema_and_tool_values(tool, call.input, context)
    # validation error -> tool_result(is_error=True, tool_use_id=call.id)
    hook_output = await pre_tool_hooks(call.id, args)
    decision, args = await resolve_hook_and_policy(hook_output, tool, args, context)
    if decision != 'allow':
        return correlated_error_result(call.id, decision)
    try:
        data = await tool.call(args, context.abort_signal)
        result = await persist_if_large_and_map(data, call.id)
        return await post_tool_hooks(result)
    except Exception as error:
        await post_tool_failure_hooks(error)
        return correlated_error_result(call.id, error)
```

```mermaid
sequenceDiagram
    participant M as 模型服务
    participant X as Tool Executor
    participant P as Hooks / Permission
    participant T as Read / Edit / Bash
    participant O as 文件系统 / OS sandbox
    participant S as 消息与任务状态
    M->>X: tool_use(name,input,id)
    X->>X: schema 与值校验 / 并发调度
    X->>P: PreToolUse + canUseTool
    alt 拒绝或中断
        P-->>X: deny / abort
        X->>S: 关联 id 的错误 / 中断状态
    else 允许
        P-->>X: allow + 可选 updatedInput
        X->>T: call
        T->>O: 读文件 / 防过期编辑 / spawn
        O-->>T: 内容 / diff / exit code
        T-->>X: 结构化数据与进度
        X->>S: tool_result + 输出引用 + 任务状态
        X->>P: PostToolUse 或 Failure hook
    end
    S-->>M: 下一请求中的结果
```

## 8. 适合个人项目借鉴的机制

1. **统一执行信封**：输入校验→授权→执行→结构化结果，一开始仅支持 read/search/edit/test；使用 TypeScript 最容易复用 Zod/AbortController，Python 也可用 Pydantic/asyncio。验证：给错误类型、禁用路径、超时命令，检查工具没有误执行且每个请求都有匹配结果。暂不实现插件市场、auto permission classifier。
2. **防过期编辑**：Read 返回内容 hash；Edit 携带 expected hash，写前再比对。验证：Read 后模拟 linter 修改，应拒绝覆盖并要求重读。独立进程竞争下需要更强 OS/锁/事务，不能仅用检查冒充原子性。
3. **输出引用和稳定替换**：完整 stdout 存 artifact，消息只保留 preview/path/hash；同 call id 的替换一经确定不重新生成。验证：连续几轮大日志，检查请求预算与旧前缀稳定，并可按需取回错误尾部。暂不实现复杂 server cache 与多层压缩。
4. **任务生命周期和分层取消**：状态机+task id+output cursor；子任务取消与主回合取消分开。验证：并行两个只读工具，一个失败不杀另一个；取消一个 shell task 后不应残留子进程/重复完成通知。个人版先不实现跨机器恢复与任意任务 exactly-once。
