from pathlib import Path
import re,json
root=Path(__file__).resolve().parents[1]
cbase='https://github.com/openai/codex/blob/ad1dbba32db4b0204d2f769c762f329dc37c8895/'
rbase='https://github.com/jwuang/claude-code-sourcemap/blob/a8a678cb6244e6770e1e421767ff0987a1d95549/'
c={
'agent-read':'codex-rs/core/src/agents_md.rs#L132-L185',
'agent-refresh':'codex-rs/core/src/agents_md_manager.rs#L65-L155',
'agents':'codex-rs/core/src/agents_md.rs#L199-L301',
'client':'codex-rs/core/src/client.rs#L1163-L1178',
'compact':'codex-rs/core/src/session/turn.rs#L1683-L1768',
'config':'codex-rs/config/src/config_layer_source.rs#L30-L50',
'entry':'codex-rs/cli/src/main.rs#L1037-L1072',
'exec':'codex-rs/core/src/tools/handlers/unified_exec/exec_command.rs#L133-L246',
'exec-entry':'codex-rs/exec/src/lib.rs#L1039-L1050',
'followup':'codex-rs/core/src/session/turn.rs#L690',
'history':'codex-rs/core/src/context_manager/history.rs#L616-L735',
'loop':'codex-rs/core/src/session/turn.rs#L641-L913',
'memory':'codex-rs/memories/write/src/start.rs#L20-L93',
'model':'codex-rs/core/src/session/mod.rs#L786-L813',
'pairing':'codex-rs/core/src/context_manager/history.rs#L1169-L1186',
'parallel':'codex-rs/core/src/tools/parallel.rs#L272-L365',
'patch':'codex-rs/core/src/tools/handlers/apply_patch.rs#L478-L625',
'policy':'codex-rs/core/src/tools/orchestrator.rs#L133-L239',
'policy-retry':'codex-rs/core/src/tools/orchestrator.rs#L390-L620',
'process':'codex-rs/core/src/unified_exec/mod.rs#L146-L195',
'prompt':'codex-rs/core/src/session/turn.rs#L1842-L1943',
'record':'codex-rs/core/src/session/mod.rs#L4117-L4148',
'registry':'codex-rs/core/src/tools/registry.rs#L729-L1040',
'resume':'codex-rs/core/src/session/mod.rs#L1735-L1806',
'snapshot':'codex-rs/Cargo.toml#L175',
'state':'codex-rs/core/src/state/session.rs#L72',
'store':'codex-rs/thread-store/src/local/mod.rs#L134',
 'tools':'codex-rs/core/src/tools/router.rs#L99-L230'}
r={
'api':'restored-src/src/services/api/claude.ts#L1265-L1301',
'auto':'restored-src/src/services/compact/autoCompact.ts#L241-L349',
'cache':'restored-src/src/services/api/claude.ts#L3063-L3109',
'compact':'restored-src/src/services/compact/compact.ts#L299-L340',
'context':'restored-src/src/utils/api.ts#L449',
'deps':'restored-src/src/query/deps.ts#L20',
'edit':'restored-src/src/tools/FileEditTool/FileEditTool.ts#L275-L468',
'entry':'restored-src/src/main.tsx#L585',
'exec':'restored-src/src/services/tools/toolExecution.ts#L599',
'followup':'restored-src/src/query.ts#L551-L568',
'instructions':'restored-src/src/utils/claudemd.ts#L790-L934',
'loop':'restored-src/src/query.ts#L181-L307',
'memory':'restored-src/src/memdir/memdir.ts#L34-L245',
'memory-path':'restored-src/src/memdir/paths.ts#L21-L76',
'micro':'restored-src/src/services/compact/microCompact.ts#L253-L292',
'model':'restored-src/src/utils/model/model.ts#L51-L97',
'nested':'restored-src/src/utils/attachments.ts#L1777-L1842',
'next':'restored-src/src/query.ts#L1715',
'output':'restored-src/src/utils/toolResultStorage.ts#L137-L410',
'parallel':'restored-src/src/services/tools/StreamingToolExecutor.ts#L129-L150',
'policy':'restored-src/src/utils/permissions/permissions.ts#L1158-L1320',
'readme':'README.md#L5-L23',
'request':'restored-src/src/query.ts#L659',
'resume':'restored-src/src/utils/sessionRestore.ts#L409-L500',
'session':'restored-src/src/utils/sessionStorage.ts#L198',
'settings':'restored-src/src/utils/settings/settings.ts#L527-L677',
'shell':'restored-src/src/utils/Shell.ts#L181-L316',
'stop':'restored-src/src/query.ts#L1223-L1305',
'subagent':'restored-src/src/tools/AgentTool/runAgent.ts#L660-L815',
 'task':'restored-src/src/Task.ts#L15-L57',
 'tools':'restored-src/src/tools.ts#L193'}
d={
'c-agents':'https://developers.openai.com/codex/guides/agents-md',
'c-config':'https://developers.openai.com/codex/config-basic',
'c-memory':'https://developers.openai.com/codex/customization/memories',
'c-release':'https://github.com/openai/codex/releases/tag/rust-v0.167.0',
'c-sandbox':'https://developers.openai.com/codex/agent-approvals-security',
'c-subagents':'https://developers.openai.com/codex/agent-configuration/subagents',
'c-win':'https://developers.openai.com/codex/windows',
'r-memory':'https://code.claude.com/docs/en/memory#agentsmd',
'r-release':'https://github.com/anthropics/claude-code/releases/tag/v2.1.318',
'r-sandbox':'https://code.claude.com/docs/en/sandboxing',
'r-setup':'https://code.claude.com/docs/en/setup',
'r-works':'https://code.claude.com/docs/en/how-claude-code-works'}
refs={**{'C-'+k:cbase+v for k,v in c.items()},**{'R-'+k:rbase+v for k,v in r.items()},**{'D-'+k:v for k,v in d.items()}}
p=root/'REPORT.md';s=p.read_text();s=s.split('\n<!-- fixed-source-references -->')[0]
used=set(re.findall(r'\[((?:C|R|D)-[\w-]+)\]',s));assert used<=refs.keys(),used-refs.keys()
p.write_text(s+'\n<!-- fixed-source-references -->\n'+''.join(f'[{key}]: {refs[key]}\n' for key in sorted(used)))
checks=[]
for prefix,items,repo in [('C',c,root.parent/'codex/repo'),('R',r,root.parent/'claude-code/sourcemap')]:
 for key,val in items.items():
  path,fragment=val.split('#');local=repo/path
  assert local.is_file(),local
  count=len(local.read_text().splitlines());line=int(re.search(r'L(\d+)',fragment).group(1));assert line<=count,(local,line,count)
  checks.append({'reference':prefix+'-'+key,'file_exists':True,'anchor_in_range':True})
(root/'evidence/report-reference-check.json').write_text(json.dumps(checks,indent=2)+'\n')
print(f'Added {len(used)} references; verified {len(checks)} source paths and line anchors locally.')
