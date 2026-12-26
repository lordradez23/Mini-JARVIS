import assert from 'node:assert/strict';
import { test } from 'node:test';
import { PGlite } from '@electric-sql/pglite';
import { createHandler } from '../lib/handler.js';

const KEY = 'k'.repeat(32);
const db = new PGlite();
const handle = createHandler(async (...query) => (await db.sql(...query)).rows, KEY);

async function call(method, query = '', body, key = KEY) {
  const response = await handle(new Request(`https://memory.test/api/memory${query}`, {
    method, headers: key ? { Authorization: `Bearer ${key}` } : {}, body: body && JSON.stringify(body),
  }));
  return { status: response.status, data: await response.json() };
}

test('nothing is readable or writable without the key', async () => {
  for (const key of [null, 'wrong', KEY + 'x']) {
    for (const method of ['GET', 'POST', 'DELETE']) {
      const body = method === 'POST' ? { fact: 'intruder' } : undefined;
      assert.equal((await call(method, '?memory=1', body, key)).status, 401);
    }
  }
  assert.throws(() => createHandler(null, ''));
  assert.deepEqual((await call('GET')).data.memories, []);
});

test('conversations are saved, searched, paged and deleted', async () => {
  await call('POST', '', { said: 'My physics exam is on Friday', reply: 'Noted, sir.' });
  await call('POST', '', { said: "Robert'); drop table turns;--", reply: 'Charming.' });
  for (let i = 0; i < 55; i++) await call('POST', '', { said: `filler ${i}`, reply: 'ok' });

  const found = (await call('GET', '?q=when+are+my+exams')).data.turns;
  assert.equal(found[0].said, 'My physics exam is on Friday');
  assert.deepEqual((await call('GET', '?q=%27%22%26%7C%21')).data.turns, []);

  const first = (await call('GET')).data.turns;
  const second = (await call('GET', `?before=${first.at(-1).id}`)).data.turns;
  assert.equal(first.length + second.length, 57);

  assert.equal((await call('DELETE', `?turn=${found[0].id}`)).status, 200);
  assert.equal((await call('GET', '?q=physics')).data.turns.length, 0);
  assert.equal((await call('POST', '', {})).status, 400);
  assert.equal((await call('DELETE', '?turn=1%20or%201=1')).status, 400);
});

test('facts are kept once and can be forgotten', async () => {
  const { id } = (await call('POST', '', { fact: 'Prefers tea' })).data;
  await call('POST', '', { fact: 'Prefers tea' });
  assert.deepEqual((await call('GET')).data.memories.map(m => m.fact), ['Prefers tea']);
  assert.equal((await call('DELETE', `?memory=${id}`)).status, 200);
  assert.deepEqual((await call('GET')).data.memories, []);
});
