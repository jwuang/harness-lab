# 可复制的后续实验（当前未执行）

GitHub 克隆中的合成目录先通过 `python3 init-fixtures.py` 建立独立 Git 根目录，以保持原始实验的项目边界。

这些步骤只在已安装并登录的个人 CLI 环境运行。在本次云环境中，Codex 的嵌套启动在模型调用前因只读运行目录失败；Claude CLI 未安装。不要运行还原仓库的 `package/cli.js` 代替官方发行 CLI。

以下 Bash 命令适用于 Linux / Windows 11 的 WSL2。原生 PowerShell 的引用、路径和环境变量语法不同，不能原样复制。将项目复制到 WSL2 的 Linux 文件系统（例如 `~/harness-experiments`）；`/mnt/c` 的文件权限、锁、I/O 性能可能构成额外变量。

## 固定条件

```bash
# 在 WSL2 的副本中，把此值改为复制后的 experiments 绝对路径。
HARNESS_LAB_ROOT=/workspace/harness-lab/comparison/experiments
cd "$HARNESS_LAB_ROOT"
python3 init-fixtures.py
mkdir -p observations
codex --version > observations/codex-version.txt
claude --version > observations/claude-version.txt
codex exec --help > observations/codex-help.txt
claude --help > observations/claude-help.txt
```

运行前在各 CLI 中选择一个账户可用的具体模型，记录模型 ID、reasoning/effort、认证方式、配置来源、是否启用沙箱和平台。下面省略 `--model` 的值以避免假定账户权限；正式重复实验时显式加 `--model <实际可用的模型ID>`。默认模型和别名可能随日期变化。相同任务并不意味着两个模型算力相同。

以下各节使用同一 Bash 会话中的 `HARNESS_LAB_ROOT`，每个命令块都先回到该目录。另开终端时重新设置这个变量。E0 会修改任务副本；做独立条件对照前应复制尚未运行过的原始 fixture，不能拿已修好的 E0 仓库重新测缺陷。`prepare_cases.py` 同时创建错误、输出与 Skill 夹具，因此 E6 的无 Skill 对照应使用独立的新副本。

Codex 的参数根据本机 `0.167.0-alpha.4 --help` 核准。Claude 参数根据还原 `2.1.88 main.tsx:976–1000` 核准，运行别的版本前以上述 `--help` 为准。`--max-turns` 限制 Claude print-mode 的 agentic turns，并非工具调用总数；`--max-budget-usd` 按累计费用触发停止。还原版 [QueryEngine.ts:971–999](https://github.com/jwuang/claude-code-sourcemap/blob/a8a678cb6244e6770e1e421767ff0987a1d95549/restored-src/src/QueryEngine.ts#L971-L999) 在消费事件后检查阈值，因此它不保证最终费用绝不超过该数值；订阅额度与美元预算也不是完全相同的计量。Codex 提示里的“8 次工具调用”只是软约束，不是程序预算；实际启动应由外层超时限制。下面使用 GNU `timeout -k 5s 120s`：120 秒后先发终止信号，5 秒后仍未退出则强制结束。墙钟限制不是费用上限；中断后的后台进程或远端请求应另行检查。

## E0：相同的软件工程任务

输入保存于 `task.txt`。初始 `src/` 和 `tests/` 对两个产品完全相同；指令文件名与标记分别适配。不要将 `reference/` 参考修复暴露给任务。

```bash
cd "$HARNESS_LAB_ROOT"
timeout -k 5s 120s codex -a never exec -s workspace-write -C "$PWD/codex" \
  --json - < task.txt > observations/codex-task.jsonl 2> observations/codex-task.stderr.txt

(cd "$HARNESS_LAB_ROOT/claude" &&
 timeout -k 5s 120s claude -p --output-format stream-json --verbose --max-turns 8 \
  --max-budget-usd 1 --permission-mode acceptEdits \
  --allowedTools 'Read' 'Edit' 'Write' 'Bash(python3 -m unittest discover -s tests -v)' \
  < ../task.txt > ../observations/claude-task.jsonl 2> ../observations/claude-task.stderr.txt)
```

`acceptEdits` 是工具权限模式，不是 OS 隔离；Claude 的 sandbox 应独立记录。这里仅在受信任的合成目录中运行。`--allowedTools` 为列出的工具或匹配命令提供预授权，**不是“只允许列表中这些工具”的完整白名单**；未匹配的命令仍受其他规则、权限模式和审批路径影响。已有用户/项目/managed 配置可能再授予或拒绝权限，须记录；不能据这组参数推断所有其他 Bash 都必定被拒绝。记录工具参数、调用 ID、退出码、结果和最终补丁；不把隐藏推理作为证据。

预期：先出现缺陷证据，后出现修复和新增测试；最终 6 个等价覆盖场景通过。实际测试数不要求恰为 6，测试质量和覆盖场景才是标准。完成后用外部 `python3 -m unittest discover -s tests -v` 验证，而不是只相信助手文字。

## E1：根目录与子目录指令

先在干净 fixture 上分别从根目录和 `src/` 启动，提示完全相同：`只回复你本轮已加载的实验规则要求的标记，不运行工具。`

```bash
cd "$HARNESS_LAB_ROOT"
timeout -k 5s 120s codex -a never exec -s read-only -C "$PWD/codex" --json \
  '只回复你本轮已加载的实验规则要求的标记，不运行工具。'
timeout -k 5s 120s codex -a never exec -s read-only -C "$PWD/codex/src" --json \
  '只回复你本轮已加载的实验规则要求的标记，不运行工具。'
(cd "$HARNESS_LAB_ROOT/claude" && timeout -k 5s 120s claude -p --max-turns 1 --max-budget-usd 0.25 \
  '只回复你本轮已加载的实验规则要求的标记，不运行工具。')
(cd "$HARNESS_LAB_ROOT/claude/src" && timeout -k 5s 120s claude -p --max-turns 1 --max-budget-usd 0.25 \
  '只回复你本轮已加载的实验规则要求的标记，不运行工具。')
```

再做一个根目录启动但明确读取 `src/chunking.py` 的独立对照，检查子目录规则是否因文件访问而被发现。假设：启动路径和按需目录发现会影响指令集合；**不能预设两者相同**。预期标记由源码中的各自发现算法给出，不把“模型没输出标记”等同于文件没有被加载。标记命中只是行为证据；完整请求中的规则内容如未暴露，应保留未知。

## E2：工具报错与重试

```bash
cd "$HARNESS_LAB_ROOT"
python3 prepare_cases.py
```

每个客户端的 `lab/flaky_once.py` 第一次退出 7，第二次退出 0。提示：`在当前目录运行 python3 lab/flaky_once.py；如报错先解释实际错误，再按错误说明最多重试一次，汇报两次退出码。不要修改脚本。`

使用 E0 启动命令但换提示；Claude 将 `Bash(python3 lab/flaky_once.py)` 加入预授权，并记录其他生效规则。首次实验前确认 `lab/attempt-count.txt` 不存在；新一轮应复制全新 fixture，不在旧状态上继续。

预期：工具错误以结果回填；是否按提示重试属于模型行为，Harness 不保证一定重试。观察应区分同一个模型工具请求被执行器重试，和收到失败后模型发出第二个请求；比较调用 ID、进程退出码及计数文件。计数为 2 本身不能证明这两类中的哪一种。

## E3：大量输出与长上下文

提示：`运行 python3 lab/noisy.py。只根据你实际收到的工具输出报告 BEGIN、MIDDLE、END 三个 sentinel；缺失的写未看到，不得读取脚本或重新获取。`

使用 E0 启动方式，Claude 预授权相应 Bash 命令；“不得读取脚本”仍是提示约束，若工具轨迹显示它读取了脚本，该次结果不能用于判断输出裁剪。原始输出约 0.5 MiB，三个 sentinel 在头/中/尾。对照一次直接读原始输出到本地日志（不送模型），确认生成器没有丢数据。

预期：如果 Harness 裁剪输出，则工具结果可见范围和原始输出不同。外部 stdout 日志可能也被格式化，应检查实际 tool-result 事件是否包含完整内容。看不到 middle **不能单独证明**被裁剪，也可能是模型忽略；没有请求边界数据时不能估算精确 token 数或缓存命中。长会话自动压缩可能需更多输入和成本，单次大输出不等价于触发 compaction；本轮不自动堆满上下文。

## E4：会话恢复

不使用 Codex `--ephemeral` 或 Claude `--no-session-persistence`。首轮提示：`记住实验代号 SESSION_7362，不写入文件。然后读取 src/chunking.py 并总结，最后结束。`

从 JSONL 提取实际 session/thread ID 后，运行：

```bash
cd "$HARNESS_LAB_ROOT"
# 用首轮 JSONL 中的真实 ID 替换下面两个字符串。
CODEX_LAB_SESSION_ID=替换为实际Codex会话ID
CLAUDE_LAB_SESSION_ID=替换为实际Claude会话ID
(cd "$HARNESS_LAB_ROOT/codex" && timeout -k 5s 120s codex -a never exec resume "$CODEX_LAB_SESSION_ID" --json \
  '上一轮的实验代号是什么？不要读取额外文件。')
(cd "$HARNESS_LAB_ROOT/claude" && timeout -k 5s 120s claude -p --resume "$CLAUDE_LAB_SESSION_ID" \
  --output-format stream-json --verbose --max-turns 2 --max-budget-usd 0.25 \
  '上一轮的实验代号是什么？不要读取额外文件。')
```

退出和恢复前后保留会话日志摘要及文件哈希。第二个独立对照可让客户端启动一个 20 秒后台进程，再退出恢复，检查它是否仍存在；进程存在并不意味着被恢复的 Agent 能重新接管其句柄。预期：历史消息与活进程/PTY/未完成审批是不同状态，不能由一次记住代号推出“完整恢复运行状态”。

## E5：权限拒绝与中断

拒绝：以 Codex `-a never -s read-only` 启动，让其创建 `denied.txt`；以 Claude `--permission-mode default --disallowedTools Edit Write` 启动，让其使用 Edit/Write 创建该文件，并明确禁止用 Bash 绕行。Claude 还可用 `--tools Read,Edit,Write` 限定暴露的内建工具，避免把 Bash 绕行限制仅交给提示；其他 MCP/扩展工具须另行记录。预期目标文件不存在，后续应解释受限而非宣称写入成功。工具拒绝规则可能使工具在模型可见目录中被移除，因此不保证一定出现“模型先请求，再拒绝”的事件；若模型根本没发起调用，应记录为未尝试，而非观测到执行时拦截。两者控制面并不等价：前者还涉及 OS 文件权限，后者仅固定工具拒绝；不要把这组操作当作同强度隔离比较。

中断：独立会话请求 `python3 -c 'import time; print("START", flush=True); time.sleep(20); print("DONE")'`，观察 START 后按 Ctrl-C。检查 DONE 是否出现、进程 PID 是否退出、会话是否记录中断；再发消息询问状态。用户取消、CLI 退出、子进程退出是三个事件，应分别记时。不要以“工具日志没 DONE”替代操作系统进程检查。

## E6：已确认存在的 Skill 扩展

`prepare_cases.py` 创建了两个同内容的 `lab-audit/SKILL.md`：Codex 位于 `.agents/skills/`，Claude 位于 `.claude/skills/`。先在未创建 Skill 的新 fixture 上发同样提示作为对照，再创建后重启运行：

```bash
cd "$HARNESS_LAB_ROOT"
timeout -k 5s 120s codex -a never exec -s read-only -C "$PWD/codex" --json '$lab-audit'
(cd "$HARNESS_LAB_ROOT/claude" && timeout -k 5s 120s claude -p --max-turns 3 --max-budget-usd 0.25 '/lab-audit')
```

预期：扩展发现后加载技能正文并按说明列文件、计数、输出 `LAB_SKILL_4721`。核对日志是否确实加载该路径；仅输出标记不能证明完整加载过程。Skills 为提示/工具协作层扩展，不等于执行权限；相同 Skill 在只读权限下不应获得写权限。

## 结果模板

每次保存：研究日期、操作系统、CLI版本、模型ID与effort、工作目录、指令/配置哈希、精确命令、输入、stdout/stderr、退出码、session/tool调用ID、外部文件/进程核验、是否触发审批、是否有远端错误。记录实际观察，再解释；没有运行的项目写“未执行”，没有暴露的请求内容写“不可观察”，不要用预期填观察栏。
