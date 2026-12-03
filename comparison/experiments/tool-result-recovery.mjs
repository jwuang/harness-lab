// Run from the repository root with bun --no-install comparison/experiments/tool-result-recovery.mjs
import assert from 'node:assert/strict';
import { execFileSync } from 'node:child_process';
import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { transformMessages } from '../../pi-agent/repo/packages/ai/src/api/transform-messages.ts';
import { interruptedTurnClosers } from '../../deepseek-harness/repo/packages/core/session/src/repair.ts';

const root = new URL('../../', import.meta.url);
const lock = JSON.parse(readFileSync(new URL('sources.lock.json', root)));
const revisions = {};
for (const path of ['pi-agent/repo', 'deepseek-harness/repo']) {
  const revision = execFileSync('git', ['rev-parse', 'HEAD'], {
    cwd: fileURLToPath(new URL(path, root)), encoding: 'utf8',
  }).trim();
  assert.equal(revision, lock.repositories.find(repo => repo.path === path).commit);
  revisions[path] = revision;
}

// The same logical read is encoded in the two native history formats. No tool actually runs.
const call = { id: 'read-1', name: 'read', arguments: { path: 'src/chunking.py' } };
const content = [{ type: 'text', text: 'fixture contents' }];
const model = { provider: 'fixture', api: 'openai-completions', id: 'fixture', input: ['text'] };

function projectPi(hasResult) {
  const messages = [{
    role: 'assistant', provider: model.provider, api: model.api, model: model.id,
    content: [{ type: 'toolCall', ...call }], stopReason: 'toolUse', timestamp: 0,
  }];
  if (hasResult) messages.push({
    role: 'toolResult', toolCallId: call.id, toolName: call.name, content, isError: false, timestamp: 1,
  });
  const original = structuredClone(messages);
  const projection = transformMessages(messages, model);
  assert.deepEqual(messages, original);
  const results = projection.filter(m => m.role === 'toolResult');
  assert.equal(results.length, 1);
  assert.equal(results[0].toolCallId, call.id);
  assert.equal(results[0].isError, !hasResult);
  assert.equal(results[0].content[0].text, hasResult ? 'fixture contents' : 'No result provided');
  return { inputMessages: messages.length, isError: results[0].isError, text: results[0].content[0].text };
}

function closeDsh(started, hasResult) {
  const turn = 1, step = 1;
  const events = [];
  function append(type, data, extra = {}) {
    events.push({ type, seq: events.length, time: events.length, data, ...extra });
  }
  append('turn/start', { turn });
  append('step/start', { turn, step });
  append('assistant/message', { turn, step, stream: [], message: {
    id: 'assistant-1', role: 'assistant', source: { kind: 'model', provider: 'fixture', model: 'fixture' },
    content: [{ type: 'tool-call', ...call, arguments: JSON.stringify(call.arguments) }],
  } }, { surfaceOp: 'append' });
  if (started) append('tool/call', { turn, step, callId: call.id, name: call.name, arguments: JSON.stringify(call.arguments) });
  if (hasResult) append('tool/result', { turn, step, message: {
    id: 'result-1', role: 'tool', source: { kind: 'tool', callId: call.id },
    toolCallId: call.id, content, isError: false,
  } }, { surfaceOp: 'append', sourceEventSeqs: [3] });

  const closers = interruptedTurnClosers(events);
  const types = closers.map(event => event.type);
  assert.deepEqual(types, hasResult ? ['step/end', 'turn/end'] : ['tool/result', 'step/end', 'turn/end']);
  const result = closers.find(event => event.type === 'tool/result');
  const code = result?.data.error.code ?? null;
  assert.equal(code, hasResult ? null : started ? 'TOOL_OUTCOME_UNKNOWN' : 'TOOL_NOT_STARTED');
  if (result) assert.equal(result.data.message.toolCallId, call.id);
  assert.equal(closers.at(-1).data.reason.kind, 'interrupted');
  assert.deepEqual(interruptedTurnClosers([...events, ...closers]), []);
  return { code, appendedTypes: types };
}

const cases = [
  { cut: 'assistant-request-only', started: false, hasResult: false },
  { cut: 'start-recorded-no-result', started: true, hasResult: false },
  { cut: 'result-recorded-before-step-end', started: true, hasResult: true },
];
console.log(JSON.stringify({
  runtime: 'Bun ' + Bun.version, revisions, scope: 'source functions on synthetic histories',
  cases: cases.map(({ cut, started, hasResult }) => ({
    cut, pi: projectPi(hasResult), dsh: closeDsh(started, hasResult),
  })),
}, null, 2));
