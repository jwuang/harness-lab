# 官方文档核验（2026-11-06 UTC）

证据类型均为 **【官方文档说明】**。通过 Exa 读取官方网页；页面是查询日动态文档，不是固定版本快照，不能用它证明 Claude Code 2.1.88 或某个 Codex commit 的实际行为。已保存抽取文本 `official-docs-raw-{0,1,2,3}.txt` 便于复核；部分页面受字符上限截断，这些文件不是完整网站镜像。发布版本由主研究另行核验。

主研究补充的版本核验结果：本日 Codex 发布版 0.167.0，研究源码为另一个开发快照；Claude 当前发布版 2.1.318，而学习仓库声明还原版 2.1.88。主研究对 2.1.88 的 npm 版本及 GitHub release 端点查询为404，因此只能把本地包/map/还原文件内部一致作为可检查材料，不能把它认证成官方对应发行二进制。详细发布元数据以主报告为准。

## 最容易误用的版本差异

1. 当前 Claude 文档的 **AGENTS.md 直接加载明确要求 v2.1.277+**。默认仅在 cwd 及祖先目录没有 CLAUDE.md、.claude/CLAUDE.md、CLAUDE.local.md 时自动使用 AGENTS.md；用户级/组织级 CLAUDE.md 和 rules 不阻止此 fallback。可通过内置插件配置同时加载两种文件。**不能归给还原版 2.1.88**；旧版通用做法是 CLAUDE.md 内 `@AGENTS.md` 导入。[官方 memory](https://code.claude.com/docs/en/memory#agentsmd)
2. 当前 Claude how-it-works 写 **v2.1.283+** interactive terminal/VS Code 的内置起始权限模式为 auto，旧版还受计划种类影响。不能把这个默认值用于 2.1.88。[官方工作原理](https://code.claude.com/docs/en/how-claude-code-works#control-what-claude-can-do)
3. Codex 已有独立本地自动 memory，当前文档列为 **off by default / experimental**；不要写“Codex 只有 AGENTS.md，没有跨会话记忆”。ChatGPT web memory 与本地 Codex memory 分离。[Codex Memories](https://developers.openai.com/codex/customization/memories)、[feature 表](https://developers.openai.com/codex/config-basic#feature-flags)
4. 当前 Codex hooks 与 multi_agent 均列为 stable、默认 true。不可沿用早期“Codex 只有 notify hook / 没有 subagent”的结论。[配置基础](https://developers.openai.com/codex/config-basic#feature-flags)
5. 当前 Claude 文档还出现 mods、PowerShell tool、EndConversation 和更新的 MCP 协议等，不应倒灌进 2.1.88 的源码调用链。

## 指令加载与真正的约束

### Codex

- 每次启动构建一次指令链（TUI 通常指每次启动会话）。全局 CODEX_HOME 中先 AGENTS.override.md，再 AGENTS.md，只取首个非空文件。项目从 Git root 到 cwd，每层依次找 AGENTS.override.md → AGENTS.md → fallback 文件，每层最多一个；无 project root 时只查 cwd。root→cwd 拼接，后面的指导更具体，文档用“override”描述提示效果；这不等于程序把冲突自然语言解析成确定性规则。[AGENTS 指南](https://developers.openai.com/codex/guides/agents-md#how-codex-discovers-guidance)
- 默认 project_doc_max_bytes 32 KiB；文档说到 cwd 停止，不会在启动时把所有后代 AGENTS.md 递归预加载。源码是否另有动态技能/工具路径引导，应由固定源码另证，不把 Claude 的动态子目录规则自动套给 Codex。[同页](https://developers.openai.com/codex/guides/agents-md)
- 当前配置优先级（高→低）：CLI flags/-c → trusted 项目 .codex/config.toml（越近cwd越高）→ --profile 独立 profile 文件 → ~/.codex/config.toml → /etc/codex/config.toml → built-ins。requirements.toml 是组织约束，不是普通可覆盖低层默认值。untrusted 项目跳过项目 config/hooks/rules，global 仍加载。[Config basics](https://developers.openai.com/codex/config-basic#configuration-precedence)

### Claude Code

- CLAUDE.md 是上下文，不是强制执行的配置。当前文档明确：需要无论模型如何决定都阻止动作时用 permission/managed settings/PreToolUse，而不是写在 CLAUDE.md。[Memory](https://code.claude.com/docs/en/memory#claudemd-vs-auto-memory)、[Permissions](https://code.claude.com/docs/en/permissions)
- cwd 与祖先的 CLAUDE.md / CLAUDE.local.md 启动加载，root→cwd 追加，同层 local 在后；发现的文件 **concatenate rather than override**。冲突时模型可能任意选一条，不能当成 CSS 式确定优先级。[How CLAUDE.md files load](https://code.claude.com/docs/en/memory#how-claudemd-files-load)
- 当前文档：子目录规则在 Read/Write/Edit 或被认定为读文件的 Bash cat/head 等操作时按需加载。`.claude/rules/*.md` 可由 paths frontmatter 限定，减少无关规则上下文；不是启动递归全仓灌入。注意部分 Bash 路径行为是否在 2.1.88 存在要查源码。[Memory](https://code.claude.com/docs/en/memory#organize-rules-with-clauderules)
- `@path` 导入支持相对/绝对路径、递归最多四跳；用户文件与项目外部导入有不同信任规则。导入只是组织文本，不降低启动 token 成本。[Import additional files](https://code.claude.com/docs/en/memory#import-additional-files)

## Context、session 与 memory

| 层次 | Codex 当前官方说明 | Claude 当前官方说明 |
|---|---|---|
| 项目持久指导 | AGENTS.md；团队必须遵守的事项应写这里，memory 只是 recall | CLAUDE.md/规则；上下文指导而非程序强制 |
| 会话持久化 | app-server 文档提供 thread/resume、fork、read、compaction；持久日志与当前 loaded thread 分离 | 每条消息/tool use/result 写 ~/.claude/projects 下明文 JSONL，continue/resume 继续同一session id，fork 新id |
| 压缩 | thread/compact/start 异步触发并有 contextCompaction 生命周期事件；具体CLI触发与算法以源码为准 | 接近上限自动总结，早期细节可能丢失；/compact 可给focus；单个巨大输出反复灌满会停止重压缩并报 thrashing |
| 跨会话学习 | ~/.codex/memories；启用后从eligible旧任务后台抽取/整合，跳过活跃/短任务，受空闲时间与剩余额度限制 | 本地会话 auto memory 默认启用；按repo共享跨worktree；MEMORY.md索引+topic文件；当前启动只读前200行或25KB（较小者） |
| 扩展上下文成本 | skills初始载name/description/path，完整SKILL.md按需；当前目录列表预算上下文窗口2%或未知时8000字符 | skills描述初始载、正文按需；MCP工具定义默认deferred，通过tool search加载；subagent独立context只返回摘要 |

来源：[Codex Memories](https://developers.openai.com/codex/customization/memories)、[Codex App-server](https://developers.openai.com/codex/app-server)、[Codex Skills](https://developers.openai.com/codex/skills)、[Claude 工作原理](https://code.claude.com/docs/en/how-claude-code-works)、[Claude Memory](https://code.claude.com/docs/en/memory)。表格不能证明跨版本具体 token 阈值/序列化格式一致。

重要边界：Claude resume恢复历史和文件checkpoint，不保证重新创建失去的OS进程。checkpoint只覆盖受支持文件编辑，远程数据库/API/部署不在回滚范围；当前文档还说恢复跳过symlink/hardlink。不要把“恢复会话”解释成分布式事务回滚。[Claude工作原理](https://code.claude.com/docs/en/how-claude-code-works#work-with-sessions)

## 权限、沙箱与 Windows 11 / WSL2

**审批是执行前策略，沙箱是执行中OS边界；二者不等价。** Codex 的 `never` 是不向用户请求审批，不会因此消除 sandbox。network_proxy 也不授予网络访问：底层network off时仍off。[Codex Sandbox](https://developers.openai.com/codex/sandboxing)、[Agent approvals & security](https://developers.openai.com/codex/agent-approvals-security)

Claude permission rules 由程序而非模型执行，顺序 deny→ask→allow；更具体allow不能覆盖deny。sandbox auto-allow与permission mode是分立控制，切勿将auto权限classifier和sandbox auto-allow看作同一机制。[Claude Permissions](https://code.claude.com/docs/en/permissions)、[Sandbox](https://code.claude.com/docs/en/sandboxing)

| 平台/范围 | Codex 当前文档 | Claude 当前文档 |
|---|---|---|
| macOS | Seatbelt / sandbox-exec | shell sandbox使用Seatbelt |
| Linux / WSL2 | bwrap + seccomp；WSL2使用Linux实现；装bubblewrap | shell sandbox依赖bubblewrap+socat，optional seccomp用于Unix socket阻断 |
| WSL1 | 0.114及以前支持；0.115起Linux改bwrap后不支持 | 可运行CLI；不支持sandbox |
| Windows 11原生 | 推荐原生elevated sandbox（低权sandbox账户/ACL/firewall）；unelevated是restricted token/ACL/环境级offline较弱fallback；elevated需管理员批准setup | CLI可原生运行；当前Git for Windows可选，有则Bash无则PowerShell；**不支持shell sandbox** |
| 沙箱覆盖 | CLI命令的OS约束；工具/远端服务仍须逐类查看 | **仅shell命令及其子进程**；Read/Edit/Write、MCP servers、hooks在这个sandbox外 |

来源：[Codex Windows](https://developers.openai.com/codex/windows)、[Codex OS sandbox](https://developers.openai.com/codex/agent-approvals-security#os-level-sandbox)、[Claude Sandbox](https://code.claude.com/docs/en/sandboxing)、[Claude Setup](https://code.claude.com/docs/en/setup#set-up-on-windows)。

WSL2 特别细节：调用 cmd.exe、powershell.exe 或 /mnt/c 中Windows二进制可经Unix socket交给Windows host；Claude文档称要安装optional seccomp才有socket阻断，allowAllUnixSockets会放开全部Unix sockets。因此“运行在WSL2”不是本身完整安全边界。[Claude WSL2 notes](https://code.claude.com/docs/en/sandboxing#set-up-linux-and-wsl2)

研究和复现建议（设计建议，不是产品事实）：用户已有WSL2与Python/JS习惯，可先用WSL2 Linux repo和工具链统一对照；原生PowerShell/NTFS ACL的结果另列，避免把OS差异误归Harness。

## 扩展与编排

- **Skills** 扩展指导/工作流，以description触发与正文按需加载节省上下文；不是新的OS权限。Codex `.agents/skills` 支持cwd至repo root、用户、管理员与系统层；Claude `.claude/skills` 和手动/模型调用开关、fork context以其当前docs为准。[Codex Skills](https://developers.openai.com/codex/skills)、[Claude Skills](https://code.claude.com/docs/en/skills)
- **MCP** 扩展工具/资源/服务。Codex配置在config.toml，支持stdio和Streamable HTTP，server instructions随工具提供指导；OAuth登录独立操作。不能由MCP协议本身推出本机沙箱覆盖。[Codex MCP](https://developers.openai.com/codex/mcp)、[Claude MCP](https://code.claude.com/docs/en/mcp)
- **Hooks** 是程序化生命周期插入点，可为一次工具调用给拒绝/上下文/校验决定，较“请记得运行测试”的提示可验证。Codex支持PreToolUse、PermissionRequest、PostToolUse、Pre/PostCompact、UserPromptSubmit、SubagentStart/Stop、SessionStart/End、Stop；多层匹配hook都执行、同事件command hooks并发，因此一个hook不能阻止另一个已启动。non-managed hooks需trust，项目层只在trusted项目加载。[Codex Hooks](https://developers.openai.com/codex/hooks)
- Claude当前Hooks类型含command/HTTP/MCP/prompt/agent，且有更多事件；**这份当前列表不代表2.1.88**。必须按事件output schema判断是否能阻止动作，不能假定所有hook返回block都有效。[Claude Hooks reference](https://code.claude.com/docs/en/hooks)
- **Subagents** 重点是上下文隔离与结果压缩，不是“多开模型就一定更好”。当前Codex subagents默认可用、可配模型/指令、主线程汇总，token成本增加，官方建议先用于read-heavy并行以减少写冲突。Claude子agent自己的context/custom prompt/tool access/permission，返回摘要；各自请求仍占同一usage额度；subagents与跨session background agents/agent teams不可混称。[Codex Subagents](https://developers.openai.com/codex/agent-configuration/subagents)、[Claude Subagents](https://code.claude.com/docs/en/sub-agents)

## 可观察与未知

- Codex OTel为opt-in，可记录conversation/API/SSE-WebSocket/tool approvals/tool results，prompt内容默认redacted。不能把没有采集到事件当成该事件没有发生。[Agent approvals & security / telemetry](https://developers.openai.com/codex/agent-approvals-security#monitoring-and-telemetry)
- Claude `/context`、transcript、JSONL和checkpoint能观察输入/工具/保存结果，不能直接观察模型私有推理，也不能证明provider内部prompt cache、routing/classifier权重等实现。[工作原理](https://code.claude.com/docs/en/how-claude-code-works)
- 动态官方文档陈述“同一loop用于不同界面”仅证明公开产品契约；不能推出所有UI、feature gates、后台服务都同构。
- 此批只核验官方文档，不执行产品模型任务；实验观察必须由独立实验报告提供。

