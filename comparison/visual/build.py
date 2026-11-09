from pathlib import Path
import base64,json,hashlib,datetime
root=Path(__file__).resolve().parent
items={
 'codex-architecture':('architecture-codex','codex','Codex CLI · 源码架构'),
 'claude-architecture':('architecture-claude','claude','Claude Code · 还原源码架构'),
 'codex-sequence':('sequence-codex','codex-task','Codex 工程任务 · 源码重建'),
 'claude-sequence':('sequence-claude','claude-task','Claude 工程任务 · 还原源码重建'),
 'context':('dataflow-context','context','上下文与记忆 · 概念抽象'),
 'permissions':('workflow-permissions','permissions','权限关卡 · 迁移设计'),
 'recovery':('lifecycle-recovery','recovery','工具与会话恢复 · 迁移设计'),
 'mini':('architecture-mini','mini-agent','Mini Coding Agent · 最小架构'),
}
assets={};manifest=[]
for key,(folder,stem,label) in items.items():
 d=root/'.archify'/f'{folder}-20261106-160149';p=d/f'{stem}.html'
 assert p.is_file(),p
 raw=p.read_bytes();sha=hashlib.sha256(raw).hexdigest()
 matching=[]
 for receipt in d.rglob('*.finalize-summary.json'):
  j=json.loads(receipt.read_text())
  if j.get('artifact',{}).get('sha256')==sha:matching.append((receipt.stat().st_mtime,receipt,j))
 assert matching,f'No matching receipt: {p}'
 _,receipt,j=max(matching)
 for gate in ['validate','deliver','check']:assert j['gates'].get(gate)=='pass',(key,gate,j['gates'])
 assets[key]={'label':label,'path':str(p.relative_to(root)),'html':base64.b64encode(raw).decode()}
 manifest.append({'id':key,'label':label,'path':str(p.relative_to(root)),'sha256':sha,'receipt':str(receipt.relative_to(root)),'gates':j['gates'],'visual_review':j.get('visualReview')})
data=json.loads((root.parent/'visual-content.json').read_text())
local={}
for key,v in data['source_catalog'].items():
 if 'path' in v:
  p=root.parent/v['path'];assert p.is_file(),p
  local[key]={'name':p.name,'text':p.read_text()}
info={'researchDate':'2026-11-06','archifyVersion':'3.2.0','archifyCommit':'a4065941f12be7967436261d9934784e381d423c','verificationSummary':'8 张图的结构、来源（适用图）与严格产物检查通过；浏览器视觉验收受环境管理策略阻止，未标为通过。','diagrams':manifest}
def js(v):return json.dumps(v,ensure_ascii=False,separators=(',',':')).replace('<','\\u003c').replace('\u2028','\\u2028').replace('\u2029','\\u2029')
embedded='const DATA='+js(data)+';\nconst DIAGRAMS='+js(assets)+';\nconst LOCAL_DOCS='+js(local)+';\nconst BUILD_INFO='+js(info)+';'
html=(root/'src/template.html').read_text().replace('/*__CSS__*/',(root/'src/style.css').read_text()).replace('/*__DATA__*/',embedded).replace('/*__APP__*/',(root/'src/app.js').read_text())
assert not any(x in html for x in ['/*__CSS__*/','/*__DATA__*/','/*__APP__*/'])
(root/'index.html').write_text(html)
(root/'manifest.json').write_text(json.dumps(info,ensure_ascii=False,indent=2)+'\n')
print(f'Built standalone atlas: {len(html.encode())} bytes, {len(assets)} diagrams, {len(local)} embedded local documents.')
