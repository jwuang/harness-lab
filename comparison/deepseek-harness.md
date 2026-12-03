# DeepSeek Harness 研究：从插件组合到可恢复的工具回合

研究对象是 DeepSeek AI 的 `dsh`。2026-12-04 取官方预览标签 `dsh-v0.2.3-alpha.3`，提交为 `841f76d3c51966375ebed9b25512ebce4ac02079`。下文沿 `headless` 的原生工具路径拆解一次任务，Web preset 的例子单独标出。[CLI 包清单][H-version] · [启动配置说明][H-profile]

[交互架构图](visual/index.html#architecture/dsh) · [工程任务时序图](visual/index.html#sequence/dsh) · [四方对照](visual/index.html#compare)

## 先确定会话实际装载的组件

DSH 把循环本身也做成 Cordis 插件。profile 先叠加有序的 bundle，再应用 profile、用户目录和命令行补丁。按 id 替换配置行时，替换的是整份行配置。因此读某个工具的实现前，要先查本次入口挂载了哪个注册表、后端和策略。[配置层顺序与语义][H-profile]

| 配置层 | 此快照中可观察的选择 | 对研究结论的影响 |
|---|---|---|
| headless + base | 一次性 runner 建立或采用 Agent。base 挂载原生根注册表，PTC 根默认禁用，另挂载 agent-loop 与模型适配器。 | 可追踪从 CLI 到 Session 的一条确定路径。[入口][H-headless] · [实际配置][H-services] |
| Web Standard | 声明 persona、目录指令、按平台选取的 shell、文件工具和检索工具。 | 同一模型可直接看到多种操作。[Standard 配置][H-standard] |
| Web Minimal | 减少普通文件工具的能力，单独组合持久终端和压缩服务。 | 保留 shell 状态会改变多个工具步骤之间的关系。[Minimal 配置][H-minimal] |
| Web PTC | 选用 PTC 根注册表时，模型通过 `run_code` 调用生成的 TypeScript SDK。嵌套调用仍经过工具策略。 | 一次模型工具调用可以包含多次内部调用，计数口径须注明层级。[PTC 预设][H-ptc-preset] · [注册表契约][H-ptc] |

## turn 可以包含多个 step

1. headless 将任务作为 follow-up 提交。新会话通过 AgentRegistry 创建；指定会话 ID 时走采用或恢复路径。runner 监听会话事件，等待 Agent 和适用的子任务树达到空闲，并刷新会话。[建立会话][H-headless] · [提交与等待][H-follow]
2. 默认循环写入 `turn/start`，逐步准入工作并写入 `step/start`。输入、系统指令和本步能使用的工具在这道边界汇合。`agent-instructions` 插件可把目录规则放入准入批次，工具触及新路径后还可影响后续步骤。[步骤准入][H-prestep] · [循环边界][H-turn] · [指令候选][H-rules] · [动态注入][H-instruct]
3. 新会话、恢复、请求头变化或新请求序列等条件决定是否记下 `request/header`。循环从 `session.deriveMessages()` 和工具历史生成冻结请求，提交给当前适配器。模型回复经流式收集，完成后作为 `assistant/message` 进入 Session。[请求头][H-header] · [活动视图][H-projection] · [流式调用][H-stream] · [回复入账][H-dispatch]
4. 以统一的 `chunked` 修复任务为例，模型可以通过工具批次读取文件、请求修改、再提交测试命令。注册表记录 `tool/call`；执行前事件可返回 ask、拒绝或允许，允许后仍检查 guards。执行或拒绝的结果通过 `tool/result` 关联原调用，之后才有下一步所能见到的证据。[任务原文](experiments/task.txt) · [调用与结果][H-batch] · [策略分支][H-policy] · [执行实现][H-execute]
5. 没有工具调用的回复可以令本步完成。循环还会检查 next-step 队列与 `agent/turn-stopping`；无待处理工作才结束 turn。一次 turn 因此可以容纳多次模型请求。[回复处理][H-dispatch] · [收尾决定][H-turn]

审批和 OS 执行限制由不同组件实现。headless 配置在没有环境覆盖时选 `workspace-write`；base 同时挂载 sandbox-policy、shell 的沙箱组件与审批服务。对某次执行的判断需要知道具体工具和已选后端。base 也装配子 Agent 服务，headless 在相应组件存在时才等待子任务树。[headless 配置][H-mode] · [策略组合][H-presets] · [子 Agent 配置][H-subagent] · [等待条件][H-follow]

## 日志怎样成为下一次请求

Session 的事件序列保留发生过的事实，当前可见消息则由选中的事件派生。基础配置使用 JSONL 持久化后端，其写句柄单独负责持久追加。请求因此能使用已更新的消息与工具声明，也能在恢复时从相同的事件前缀开始重建。[后端配置][H-base-store] · [持久追加][H-storage] · [请求投影][H-projection]

基础压缩算法选择活动消息区间时，会把边界调整到没有未配对工具调用的位置。摘要完成后，程序追加 `compaction/summary` 与带 `surfaceOp: replace` 的替换消息，并记录源事件序号。后续请求看到摘要和保留区间，分析者仍可追溯被覆盖的输入。[选择边界][H-cut] · [提交摘要与替换][H-compact]

## 工具中断后如何决定能恢复什么

```mermaid
flowchart TD
    A["恢复时取得会话写句柄"] --> B["读取持久事件，检查未闭合的尾部"]
    B --> C{"该工具已有结果？"}
    C -->|有| D["保留结果"]
    C -->|无| E{"存在对应的 tool/call 开始记录？"}
    E -->|无| F["TOOL_NOT_STARTED"]
    E -->|有| G["TOOL_OUTCOME_UNKNOWN"]
    D --> H["按需补齐 step/end、turn/end"]
    F --> H
    G --> H
```

恢复先取得写所有权，再读取日志。只有模型提议而缺少开始记录的调用，与已经被注册表登记、却缺少结果的调用，生成不同的错误码。有开始记录只能证明调用被登记；它不足以判断外部修改是否完成。闭合事件通过原持久句柄追加，随后用整个前缀初始化会话。[恢复调用点][H-resume] · [跟踪调用][H-repair] · [生成错误码][H-unknown] · [闭合尾部][H-closure]

本仓库对三个合成的中断位置调用了上游 `interruptedTurnClosers`。前两种情况分别得出上述两个错误码，第三种已有结果，仅追加 `step/end` 和 `turn/end`。把闭合事件接回后再调用一次，三组都返回空列表。实验在内存中执行，覆盖恢复决策；进程崩溃、JSONL 写盘和完整模型任务属于此处的源码分析范围。[实验脚本](experiments/tool-result-recovery.mjs) · [实际输出](experiments/tool-result-recovery.json) · [对读 Pi 请求投影](pi-agent.md#如果上轮调用只有请求没有结果)

<!-- fixed-source-references -->
[H-base-store]: https://github.com/deepseek-ai/deepseek-harness/blob/841f76d3c51966375ebed9b25512ebce4ac02079/packages/bundle/base/cordis.patch.yml#L139-L150
[H-batch]: https://github.com/deepseek-ai/deepseek-harness/blob/841f76d3c51966375ebed9b25512ebce4ac02079/packages/core/tools/src/batch.ts#L236-L268
[H-closure]: https://github.com/deepseek-ai/deepseek-harness/blob/841f76d3c51966375ebed9b25512ebce4ac02079/packages/core/session/src/repair.ts#L80-L97
[H-compact]: https://github.com/deepseek-ai/deepseek-harness/blob/841f76d3c51966375ebed9b25512ebce4ac02079/packages/compaction/compaction-basic/src/region.ts#L487-L518
[H-cut]: https://github.com/deepseek-ai/deepseek-harness/blob/841f76d3c51966375ebed9b25512ebce4ac02079/packages/compaction/compaction-basic/src/region.ts#L119-L155
[H-dispatch]: https://github.com/deepseek-ai/deepseek-harness/blob/841f76d3c51966375ebed9b25512ebce4ac02079/packages/core/agent-loop/src/agent.ts#L547-L579
[H-execute]: https://github.com/deepseek-ai/deepseek-harness/blob/841f76d3c51966375ebed9b25512ebce4ac02079/packages/core/tools/src/pipeline.ts#L333-L355
[H-follow]: https://github.com/deepseek-ai/deepseek-harness/blob/841f76d3c51966375ebed9b25512ebce4ac02079/packages/bundle/headless/src/index.ts#L395-L421
[H-header]: https://github.com/deepseek-ai/deepseek-harness/blob/841f76d3c51966375ebed9b25512ebce4ac02079/packages/core/agent-loop/src/agent.ts#L645-L686
[H-headless]: https://github.com/deepseek-ai/deepseek-harness/blob/841f76d3c51966375ebed9b25512ebce4ac02079/packages/bundle/headless/src/index.ts#L357-L368
[H-instruct]: https://github.com/deepseek-ai/deepseek-harness/blob/841f76d3c51966375ebed9b25512ebce4ac02079/packages/context/agent-instructions/src/index.ts#L330-L363
[H-minimal]: https://github.com/deepseek-ai/deepseek-harness/blob/841f76d3c51966375ebed9b25512ebce4ac02079/packages/bundle/web-app/presets/minimal.patch.yml#L17-L49
[H-mode]: https://github.com/deepseek-ai/deepseek-harness/blob/841f76d3c51966375ebed9b25512ebce4ac02079/packages/bundle/headless/cordis.patch.yml#L18-L39
[H-policy]: https://github.com/deepseek-ai/deepseek-harness/blob/841f76d3c51966375ebed9b25512ebce4ac02079/packages/core/tools/src/pipeline.ts#L261-L303
[H-presets]: https://github.com/deepseek-ai/deepseek-harness/blob/841f76d3c51966375ebed9b25512ebce4ac02079/packages/bundle/base/cordis.patch.yml#L250-L286
[H-prestep]: https://github.com/deepseek-ai/deepseek-harness/blob/841f76d3c51966375ebed9b25512ebce4ac02079/packages/core/agent-loop/src/agent.ts#L285-L310
[H-profile]: https://github.com/deepseek-ai/deepseek-harness/blob/841f76d3c51966375ebed9b25512ebce4ac02079/docs/architecture.md#L7-L27
[H-projection]: https://github.com/deepseek-ai/deepseek-harness/blob/841f76d3c51966375ebed9b25512ebce4ac02079/packages/core/agent-loop/src/agent.ts#L705-L724
[H-ptc]: https://github.com/deepseek-ai/deepseek-harness/blob/841f76d3c51966375ebed9b25512ebce4ac02079/packages/core/tool-registry-ptc/README.md#L26-L49
[H-ptc-preset]: https://github.com/deepseek-ai/deepseek-harness/blob/841f76d3c51966375ebed9b25512ebce4ac02079/packages/bundle/web-app/presets/ptc.patch.yml#L123-L130
[H-repair]: https://github.com/deepseek-ai/deepseek-harness/blob/841f76d3c51966375ebed9b25512ebce4ac02079/packages/core/session/src/repair.ts#L124-L143
[H-resume]: https://github.com/deepseek-ai/deepseek-harness/blob/841f76d3c51966375ebed9b25512ebce4ac02079/packages/core/agent-loop/src/index.ts#L795-L819
[H-rules]: https://github.com/deepseek-ai/deepseek-harness/blob/841f76d3c51966375ebed9b25512ebce4ac02079/packages/context/agent-instructions/src/config.ts#L11-L32
[H-services]: https://github.com/deepseek-ai/deepseek-harness/blob/841f76d3c51966375ebed9b25512ebce4ac02079/packages/bundle/base/cordis.patch.yml#L532-L567
[H-standard]: https://github.com/deepseek-ai/deepseek-harness/blob/841f76d3c51966375ebed9b25512ebce4ac02079/packages/bundle/web-app/presets/standard.patch.yml#L11-L42
[H-storage]: https://github.com/deepseek-ai/deepseek-harness/blob/841f76d3c51966375ebed9b25512ebce4ac02079/packages/session/session-persistence-jsonl/src/storage.ts#L184-L211
[H-stream]: https://github.com/deepseek-ai/deepseek-harness/blob/841f76d3c51966375ebed9b25512ebce4ac02079/packages/core/agent-loop/src/agent.ts#L456-L479
[H-subagent]: https://github.com/deepseek-ai/deepseek-harness/blob/841f76d3c51966375ebed9b25512ebce4ac02079/packages/bundle/base/cordis.patch.yml#L375-L406
[H-turn]: https://github.com/deepseek-ai/deepseek-harness/blob/841f76d3c51966375ebed9b25512ebce4ac02079/packages/core/agent-loop/src/agent.ts#L323-L382
[H-unknown]: https://github.com/deepseek-ai/deepseek-harness/blob/841f76d3c51966375ebed9b25512ebce4ac02079/packages/core/session/src/repair.ts#L157-L193
[H-version]: https://github.com/deepseek-ai/deepseek-harness/blob/841f76d3c51966375ebed9b25512ebce4ac02079/apps/cli/package.json#L1-L15
