import { describe, test } from 'node:test';
import assert from 'node:assert/strict';
import { createMockDb } from '../src/db/mock-db.js';

const data = {
  items: [
    { id: 1, name: 'a', tag: 'x' },
    { id: 2, name: 'b', tag: 'y' },
  ],
};

describe('mock db', () => {
  test('findMany filters by exact field values', async () => {
    const db = createMockDb({ data });
    assert.deepEqual(
      (await db.findMany('items', { tag: 'y' })).map((row) => row.id),
      [2],
    );
    assert.equal((await db.findMany('items')).length, 2);
  });

  test('insert continues the id sequence and sets timestamps', async () => {
    const db = createMockDb({ data });
    const row = await db.insert('items', { name: 'c', id: 99 });
    assert.equal(row.id, 3, 'id from values is ignored');
    assert.ok(row.createdAt);
    assert.equal(row.createdAt, row.updatedAt);
  });

  test('returned rows are copies: mutating them does not change stored data', async () => {
    const db = createMockDb({ data });
    const row = await db.findById('items', 1);
    row.name = 'changed';
    assert.equal((await db.findById('items', 1)).name, 'a');
  });

  test('instances do not share state and never mutate the seed', async () => {
    const first = createMockDb({ data });
    const second = createMockDb({ data });
    await first.remove('items', 1);
    assert.equal(await first.findById('items', 1), null);
    assert.ok(await second.findById('items', 1));
    assert.equal(data.items.length, 2);
  });

  test('update merges changes, keeps id/createdAt and returns null for unknown ids', async () => {
    const db = createMockDb({ data });
    const row = await db.update('items', 1, { name: 'z', id: 50 });
    assert.equal(row.id, 1);
    assert.equal(row.name, 'z');
    assert.equal(row.tag, 'x');
    assert.equal(await db.update('items', 404, { name: 'z' }), null);
  });

  test('reset restores the initial data', async () => {
    const db = createMockDb({ data });
    await db.insert('items', { name: 'c' });
    await db.remove('items', 1);
    db.reset();
    assert.deepEqual(
      (await db.findMany('items')).map((row) => row.id),
      [1, 2],
    );
  });

  test('unknown table is a programming error', async () => {
    const db = createMockDb({ data });
    await assert.rejects(db.findMany('nope'), /Unknown table "nope"/);
  });
});
