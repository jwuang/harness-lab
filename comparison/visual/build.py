import base64
import hashlib
import json
from pathlib import Path

root = Path(__file__).resolve().parent
baseline = '20261106-160149'
extension = '20261204-001116'
items = {
    'codex-architecture': (f'architecture-codex-{baseline}', 'codex', 'Codex CLI · 源码架构'),
    'claude-architecture': (f'architecture-claude-{baseline}', 'claude', 'Claude Code · 还原源码架构'),
    'pi-architecture': (f'architecture-pi-{extension}', 'pi', 'Pi · 会话树与工具循环'),
    'dsh-architecture': (f'architecture-dsh-{extension}', 'dsh', 'DeepSeek Harness · headless 插件架构'),
    'codex-sequence': (f'sequence-codex-{baseline}', 'codex-task', 'Codex 工程任务 · 源码重建'),
    'claude-sequence': (f'sequence-claude-{baseline}', 'claude-task', 'Claude 工程任务 · 还原源码重建'),
    'pi-sequence': (f'sequence-pi-{extension}', 'pi-task', 'Pi 工程任务 · 源码重建'),
    'dsh-sequence': (f'sequence-dsh-{extension}', 'dsh-task', 'DeepSeek Harness 工程任务 · 源码重建'),
    'context': (f'dataflow-context-{baseline}', 'context', '上下文与记忆 · 概念抽象'),
    'permissions': (f'workflow-permissions-{baseline}', 'permissions', '权限关卡 · 迁移设计'),
    'recovery': (f'lifecycle-recovery-{baseline}', 'recovery', '工具与会话恢复 · 迁移设计'),
    'mini': (f'architecture-mini-{baseline}', 'mini-agent', 'Mini Coding Agent · 最小架构'),
}

assets, manifest = {}, []
for key, (folder, stem, label) in items.items():
    directory = root / '.archify' / folder
    diagram = directory / f'{stem}.html'
    raw = diagram.read_bytes()
    digest = hashlib.sha256(raw).hexdigest()
    matching = []
    for receipt in directory.rglob('*.finalize-summary.json'):
        result = json.loads(receipt.read_text())
        if result.get('artifact', {}).get('sha256') == digest:
            # Prefer a verified browser run, then the last authored review. Checkout mtimes vary.
            review = receipt.parent.name.removeprefix('review-')
            matching.append((result['gates'].get('browser-check') == 'pass',
                             int(review) if review.isdigit() else 0, receipt, result))
    assert matching, f'No matching receipt for {diagram}'
    _, _, receipt, result = max(matching)
    for gate in ('validate', 'deliver', 'check'):
        assert result['gates'].get(gate) == 'pass', (key, gate)
    path = diagram.relative_to(root).as_posix()
    assets[key] = {'label': label, 'path': path, 'html': base64.b64encode(raw).decode()}
    manifest.append({'id': key, 'label': label, 'path': path, 'sha256': digest,
                     'receipt': receipt.relative_to(root).as_posix(), 'gates': result['gates'],
                     'visual_review': result.get('visualReview')})

data = json.loads((root.parent / 'visual-content.json').read_text())
local = {}
for key, source in data['source_catalog'].items():
    if 'path' in source:
        path = root.parent / source['path']
        local[key] = {'name': path.name, 'text': path.read_text()}

passed = sum(item['gates'].get('browser-check') == 'pass' for item in manifest)
info = {'researchDate': data['meta']['extension_date'], 'baselineDate': data['meta']['research_date'],
        'archifyVersion': '3.2.0', 'archifyCommit': 'a4065941f12be7967436261d9934784e381d423c',
        'verificationSummary': f'{len(manifest)} 张图均通过结构与严格产物检查。{passed} 张有通过的独立浏览器回执；各图检查状态见 manifest.json。',
        'diagrams': manifest}


def js(value):
    return json.dumps(value, ensure_ascii=False, separators=(',', ':')).replace('<', '\\u003c').replace('\u2028', '\\u2028').replace('\u2029', '\\u2029')


embedded = '\n'.join(f'const {name}={js(value)};' for name, value in
                     [('DATA', data), ('DIAGRAMS', assets), ('LOCAL_DOCS', local), ('BUILD_INFO', info)])
html = (root / 'src/template.html').read_text()
for marker, value in [('/*__CSS__*/', (root / 'src/style.css').read_text()), ('/*__DATA__*/', embedded),
                      ('/*__APP__*/', (root / 'src/app.js').read_text())]:
    assert html.count(marker) == 1, marker
    html = html.replace(marker, value)
(root / 'index.html').write_text(html)
(root / 'manifest.json').write_text(json.dumps(info, ensure_ascii=False, indent=2) + '\n')
print(f'Built standalone atlas: {len(html.encode())} bytes, {len(assets)} diagrams, {len(local)} embedded local documents.')
