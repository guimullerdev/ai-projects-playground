import { beforeEach, describe, test } from 'node:test';
import assert from 'node:assert/strict';
import { createMockDb } from '../src/db/mock-db.js';
import { ConflictError, NotFoundError, ValidationError } from '../src/lib/errors.js';
import { createTasksService } from '../src/services/tasks.service.js';
import { createUsersService } from '../src/services/users.service.js';

let users;
let tasks;

beforeEach(() => {
  const db = createMockDb();
  users = createUsersService({ db });
  tasks = createTasksService({ db, users });
});

// Asserts the error type and, when given, the per-field details.
const rejectsWith = (promise, Type, details) =>
  assert.rejects(promise, (error) => {
    assert.ok(error instanceof Type, `expected ${Type.name}, got ${error.name}`);
    if (details) assert.deepEqual(error.details, details);
    return true;
  });

describe('users service', () => {
  test('create trims the name and lowercases the email', async () => {
    const user = await users.create({ name: '  Davi  ', email: ' DAVI@Example.com ' });
    assert.equal(user.name, 'Davi');
    assert.equal(user.email, 'davi@example.com');
  });

  test('create reports every invalid field at once', async () => {
    await rejectsWith(users.create({ name: '', email: 'nope' }), ValidationError, {
      name: 'must have at least 1 character(s)',
      email: 'must be a valid email',
    });
  });

  test('create rejects an email already in use, ignoring case', async () => {
    await rejectsWith(users.create({ name: 'Other Ana', email: 'ANA@example.com' }), ConflictError);
  });

  test('getById validates the id and reports missing users', async () => {
    await rejectsWith(users.getById('abc'), ValidationError, { id: 'must be a positive integer' });
    await rejectsWith(users.getById('99'), NotFoundError);
    assert.equal((await users.getById('1')).name, 'Ana Souza');
  });
});

describe('tasks service', () => {
  test('list filters by done and userId from query strings', async () => {
    const pending = await tasks.list({ done: 'false' });
    assert.ok(pending.length > 0);
    assert.ok(pending.every((task) => task.done === false));

    const fromAna = await tasks.list({ userId: '1' });
    assert.deepEqual(fromAna.map((task) => task.id), [1, 2]);
  });

  test('list rejects filters it cannot parse', async () => {
    await rejectsWith(tasks.list({ done: 'maybe' }), ValidationError, {
      done: 'must be "true" or "false"',
    });
  });

  test('create defaults done to false and ignores fields outside the schema', async () => {
    const task = await tasks.create({ title: 'New task', userId: 2, id: 1, createdAt: 'hacked' });
    assert.equal(task.done, false);
    assert.equal(task.id, 6);
    assert.notEqual(task.createdAt, 'hacked');
  });

  test('create rejects a user that does not exist', async () => {
    await rejectsWith(tasks.create({ title: 'New task', userId: 99 }), ValidationError, {
      userId: 'user 99 does not exist',
    });
  });

  test('update changes only the given fields', async () => {
    const task = await tasks.update('2', { done: true });
    assert.equal(task.done, true);
    assert.equal(task.title, 'Split rules into .claude/rules');
  });

  test('update needs at least one known field', async () => {
    await rejectsWith(tasks.update('2', { userId: 3 }), ValidationError);
  });

  test('remove deletes the task and fails the second time', async () => {
    await tasks.remove('1');
    await rejectsWith(tasks.getById('1'), NotFoundError);
    await rejectsWith(tasks.remove('1'), NotFoundError);
  });

  test('listByUser returns 404-style error for an unknown user', async () => {
    assert.equal((await tasks.listByUser('3')).length, 1);
    await rejectsWith(tasks.listByUser('42'), NotFoundError);
  });
});
