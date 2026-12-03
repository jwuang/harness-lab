# 同一任务与小实验：实际结果及证据边界

实验日期：2026-11-06 UTC。环境：云端 Linux `6.18.57 x86_64`，Python 3.12.14；**不是 Windows 11 或 WSL2 实测**。所有合成数据位于 [experiments/](experiments)，未修改两个研究对象的源码仓库。没有安装或执行第三方还原版 CLI。

## 实际完成的检查

| 检查 | 操作与观察 | 允许得出的结论 |
|---|---|---|
| Codex CLI 可用性 | `codex --version` → `codex-cli 0.167.0-alpha.4`；help/exec help/resume help 均退出0 | 本环境有官方 CLI 命令，但版本与 checkout 的具体对应关系仍未证明 |
| 认证预检 | `codex login status` → `Logged in using ChatGPT`；未读取凭证值 | CLI 报告存在 ChatGPT 登录状态；不证明远端权限与本地运行条件全部就绪 |
| Claude CLI 可用性 | `command -v claude` 无结果 | 本环境 PATH 下无 Claude CLI，未进行模型实验 |
| 合成初始缺陷 | `python3 -m unittest discover -s tests -v`，2 tests，1 failure | `chunked([1,2,3,4,5],2)` 实际为 `[[1,2],[3,4]]`，丢失 `[5]` |
| Codex 单任务尝试 | `codex -a never exec --ignore-user-config -s workspace-write --ephemeral -C <fixture> --json -`，输入 task.txt；0.21s退出1，JSONL为空 | 启动在 app-server 初始化阶段因只读文件系统失败；**不能声称模型收到输入、工具执行或权限判断已发生** |
| 独立参考修复验证 | 研究脚本仅在 reference/ 修正边界、增加非法 size 验证，运行6 tests全部通过 | 测试夹具可用且存在小范围可验证修复；**这不是任一产品自动修复成功的证据** |
| 文件隔离检查 | codex/、claude/ 的 `git status --porcelain` 为空 | 实际失败启动没有留下可见工作树更改 |

【实验观察】失败的原文是 `Error: failed to initialize in-process app-server client: Read-only file system (os error 30)`。同时有创建 PATH aliases 失败的警告。`--ephemeral` 并未消除初始化所需写入；仅凭该错误无法定位具体文件，也不能推断 Codex 普通用户环境不可运行。没有改写 `HOME`/`CODEX_HOME`、读取认证文件或降低既有权限来绕过这个约束。

原始证据：

- [预检命令与退出码](experiments/preflight.json)
- [Codex 实际运行命令、时长和退出码](experiments/codex-run.json)
- [Codex 实际 stderr](experiments/logs/codex-task.stderr.txt)
- [缺陷测试日志](experiments/logs/baseline.stderr.txt)
- [参考修复补丁](experiments/reference.patch) 与 [6 tests 验证日志](experiments/logs/reference.stderr.txt)
- [实际文件隔离结果](experiments/verification.json)

## 同一标准任务

两个目录的 `src/chunking.py` 与 `tests/test_chunking.py` 完全相同：

```python
def chunked(items, size):
    return [items[index:index + size]
            for index in range(0, len(items) - 1, size)]
```

固定输入：[task.txt](experiments/task.txt)。要求修复完整分块、空输入、非法 size，新增回归测试、执行 unittest、解释真实结果。根目录和 `src/` 下分别放置对应产品的指令文件，使用不同标记方便识别。实际 Codex 运行没有进入可观察 Agent Loop，Claude 没有启动。因此报告中的正常流程时序图与伪代码应标为**基于源码重建**，不能标为这次真实任务 trace。

## 六组实验记录

| 实验 | 假设与预期 | 实际观察/状态 | 解释边界 |
|---|---|---|---|
| E1 根/子目录规则 | 改变 cwd 或读取子目录文件可能改变加载指令；从根和子目录分别启动，输出实验标记 | **未执行**，仅准备两个深度的 AGENTS.md/CLAUDE.md | “不输出标记”不等于“没加载指令”；还需加载日志或请求边界证据 |
| E2 工具错误 | 合成工具首次退出7、第二次退出0；观察模型是否发出重试请求 | **未执行**，提供 flaky_once.py 生成脚本 | 执行器内部重试与模型收到错误后再次调用要分开；不能把预期重试当强制机制 |
| E3 大输出/长上下文 | 0.5MiB 输出的头中尾 sentinel 检测可见范围；长会话另测压缩 | **未执行**，提供 noisy.py 生成脚本 | 单次大输出不等于上下文满；模型漏答、工具截断、请求裁剪有替代解释 |
| E4 会话恢复 | 退出后按 session ID 恢复实验代号，另测后台进程 | **未执行**；Codex resume flags 已由本地help确认 | 持久历史不等于 PTY、进程句柄、审批状态恢复 |
| E5 拒绝/中断 | 在只读/拒绝配置下写入应失败，取消睡眠进程后检查 PID与事件 | **未执行**；本轮发生的是启动错误，不是工具权限拒绝 | CLI startup failure 不能充当 sandbox/permission 行为证据 |
| E6 扩展 | 创建 lab-audit Skill 后显式调用，应增加特定行为而不增加权限 | **未执行**，提供两个产品的 Skill 文件生成器 | Skills 加载和模型遵循要分开；同名概念不保证同生命周期 |

所有实验的精确命令、输入、预期、控制变量和结果模板见 [RUNBOOK.md](experiments/RUNBOOK.md)。可先在 WSL2 中运行；原生 Windows 另作一组记录，不能把 Linux 结果直接泛化。

【还原源码证实】Claude print/resume/stream flags 的当前复现依据：[2.1.88 `main.tsx:976–1000`](https://github.com/jwuang/claude-code-sourcemap/blob/a8a678cb6244e6770e1e421767ff0987a1d95549/restored-src/src/main.tsx#L976-L1000)，并非已经运行此二进制。未来使用其他发行版本必须重新核对帮助和默认行为。

## 可观察与不可观察

本次可观察的是 CLI version/help/status、初始化错误、Python测试结果和文件状态；没有真实模型请求、工具调用ID、模型token用量或缓存命中率。设计好的 JSONL trace 也不自动暴露完整系统提示或服务端状态。不得使用模型私有推理作为轨迹。

后续比较应固定或记录模型、effort、CLI版本、配置、文件系统、权限、网络、上下文长度和缓存冷热；每种条件至少重复多次。即便完整任务跑通，也只能说明该配置与该任务下的行为，不能据一次成败排名产品或将模型能力全部归因于 Harness。

## 2026-12-04：Pi 与 DSH 的工具结果恢复

在同一个合成 read 调用的三个中断位置，直接运行 Pi 的 `transformMessages` 与 DSH 的 `interruptedTurnClosers`。运行环境为 Bun 1.3.14，只依赖两个源码子模块，不调用模型。两次缺少结果时 Pi 均产生带原 ID 的错误结果；DSH 按开始记录的有无返回 `TOOL_NOT_STARTED` 或 `TOOL_OUTCOME_UNKNOWN`。已有结果时两者都保留原结果。将修复事件接回 DSH 历史再次恢复，每组均无新增事件。[逐项结果](experiments/tool-result-recovery.json) · [输入与断言](experiments/tool-result-recovery.mjs)

从仓库根目录复现：

```bash
git submodule update --init pi-agent/repo deepseek-harness/repo
bun --no-install comparison/experiments/tool-result-recovery.mjs
```

这项实验覆盖请求投影与会话恢复中的函数决策。11 月的六组 CLI 行为实验继续采用原记录中的执行状态。
