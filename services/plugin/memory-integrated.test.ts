import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';

import {test} from 'node:test';

const source = './web/apps-sdk-ui/src/';
const {decode} = await import(source + 'contracts.ts');
const {connectHost} = await import(source + 'host.ts');

const id = n => '00000000-0000-4000-8000-' + String(n).padStart(12, '0');
const envelope = items => ({state:'ready', schemaVersion:1, items});
const row = id => ({id});

test('ready results keep IDs in observer order and record the successful receipt', () => {
  const before = Date.now();
  const result = decode('memory', envelope([row(id(2)), row(id(1))]));
  assert.equal(result.status, 'ready');
  assert.deepEqual(result.memory.ids, [id(2), id(1)]);
  assert.ok(result.memory.receivedAt >= before && result.memory.receivedAt <= Date.now());
  assert.deepEqual(Object.keys(result.memory).sort(), ['ids', 'receivedAt']);
  assert.equal(result.message, 'Connected to Mem0.');
});

test('empty, disconnected and unavailable have distinct meanings', () => {
  const empty = decode('memory', envelope([]));
  assert.equal(empty.status, 'ready');
  assert.deepEqual(empty.memory.ids, []);
  for (const state of ['disconnected', 'unavailable']) {
    const result = decode('memory', {state});
    assert.equal(result.status, state);
    assert.equal(result.memory, undefined);
  }
});

test('malformed data, raw fields, unverified timestamps and duplicate IDs fail closed', () => {
  for (const payload of [
    null,
    {results:[{id:id(1), memory:'Fictional greenhouse note'}]},
    {...envelope([]), schemaVersion:2},
    {...envelope([]), updatedAt:'2026-12-25T00:00:00Z'},
    envelope([{id:id(1), memory:'Fictional quartet note'}]),
    envelope([{id:id(1), created_at:'2026-12-25T00:00:00Z'}]),
    envelope([row(id(1)), row(id(1))]),
    envelope([row(id(1) + '\n')]),
    envelope([row('<script>')]),
    envelope(Array(1)),
    envelope(Array.from({length:31}, (_, i) => row(id(i)))),
  ]) {
    const result = decode('memory', payload);
    assert.equal(result.status, 'unavailable');
    assert.equal(result.memory, undefined);
    assert.doesNotMatch(JSON.stringify(result), /Fictional|<script>/);
  }
  assert.equal(decode('memory', envelope(Array.from({length:30}, (_, i) => row(id(i))))).memory.ids.length, 30);
});

test('host uses the fixed tool, rejects stale replies, and clears on hide and teardown', () => {
  class FakeSurface {
    listeners = new Map();
    addEventListener(name, listener) { this.listeners.set(name, listener); }
    removeEventListener(name) { this.listeners.delete(name); }
    emit(name, event) { this.listeners.get(name)?.(event); }
  }
  const sent = [];
  const results = [];
  const readiness = [];
  const timers = new Map();
  let nextTimer = 0;
  globalThis.window = Object.assign(new FakeSurface(), {
    parent:{postMessage:(message, origin) => sent.push({message, origin})},
    setTimeout(callback) { timers.set(++nextTimer, callback); return nextTimer; },
    clearTimeout(handle) { timers.delete(handle); },
  });
  globalThis.document = Object.assign(new FakeSurface(), {visibilityState:'visible'});
  const bridge = connectHost(value => results.push(value), value => readiness.push(value));
  const fromHost = data => window.emit('message', {source:window.parent, origin:'https://example.invalid', data:{jsonrpc:'2.0', ...data}});
  try {
    fromHost({id:1, result:{protocolVersion:'2026-01-26'}});
    assert.deepEqual(readiness, [true]);
    bridge.load('memory');
    const request = sent.at(-1).message;
    assert.deepEqual(request.params, {name:'memory.metadata_list', arguments:{}});
    fromHost({id:request.id, result:{structuredContent:envelope([row(id(1))])}});
    assert.deepEqual(results.at(-1).memory.ids, [id(1)]);

    bridge.load('memory');
    const stale = sent.at(-1).message.id;
    bridge.load('tasks');
    assert.deepEqual(sent.at(-1).message.params,{name:'life_os.read',arguments:{view:'tasks'}});
    fromHost({id:stale, result:{structuredContent:envelope([row(id(2))])}});
    assert.equal(results.at(-1).status, 'loading');
    assert.equal(results.at(-1).memory, undefined);

    bridge.load('memory');
    const hidden = sent.at(-1).message.id;
    document.visibilityState = 'hidden';
    document.emit('visibilitychange');
    fromHost({id:hidden, result:{structuredContent:envelope([row(id(2))])}});
    assert.equal(results.at(-1).status, 'idle');
    assert.equal(results.at(-1).memory, undefined);

    document.visibilityState = 'visible';
    bridge.load('memory');
    timers.get(nextTimer)();
    assert.equal(results.at(-1).status, 'unavailable');
    assert.equal(results.at(-1).memory, undefined);
    bridge.load('memory');
    fromHost({id:sent.at(-1).message.id, result:{isError:true}});
    assert.equal(results.at(-1).status, 'unavailable');
    fromHost({method:'ui/resource-teardown', id:123});
    assert.equal(results.at(-1).status, 'closed');
    assert.deepEqual(readiness, [true, false]);
  } finally {
    bridge.dispose();
  }
});

test('Memory view shows passive status, only bounded authorized text previews, and no UUID rows', () => {
  const read = file => readFileSync(source + file, 'utf8');
  assert.match(read('App.tsx'), /view==='memory'\?<Memory result=\{result\} readSelected=/);
  assert.doesNotMatch(read('App.tsx'), /connection-row|>Refresh</);
  assert.match(read('App.tsx'), /!closed&&<div/);
  const view = read('Memory.tsx');
  assert.match(view, /result.status === 'ready'/);
  assert.match(view, /snapshot\.ids\.includes\(row.id\)/);
  assert.match(view, /previews.length > 5/);
  assert.match(view, /memory-row-text/);
  assert.match(view, /\{row.text\}/);
  assert.match(view, /No memories selected\./);
  assert.match(view, /Memory previews aren’t connected yet/);
  assert.match(view, /Search shown memories/);
  assert.match(view, /Saving not connected/);
  assert.match(view, /Date unknown/);
  assert.doesNotMatch(view, /dangerouslySetInnerHTML|fetch\(|updatedAt|created_at|snapshot\.ids\.map|>\{id\}<\/li>/);
});
