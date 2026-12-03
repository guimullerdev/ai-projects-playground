// HTTP contract tests: real server on a random port, plain fetch.
import { after, before, beforeEach, describe, test } from 'node:test';
import assert from 'node:assert/strict';
import { createServer } from 'node:http';
import { createApp } from '../src/app.js';
import { createMockDb } from '../src/db/mock-db.js';

const silentLogger = { info() {}, error() {} };

let server;
let baseUrl;
let db;

before(async () => {
  db = createMockDb();
  server = createServer(createApp({ db, logger: silentLogger }));
  await new Promise((resolve) => server.listen(0, '127.0.0.1', resolve));
  baseUrl = `http://127.0.0.1:${server.address().port}`;
});

beforeEach(() => db.reset());

after(async () => {
  server.closeAllConnections();
  await new Promise((resolve) => server.close(resolve));
});

/** Sends a request; objects are sent as JSON, strings as-is. */
async function request(method, path, body) {
  const response = await fetch(baseUrl + path, {
    method,
    headers: body === undefined ? {} : { 'content-type': 'application/json' },
    body: body === undefined || typeof body === 'string' ? body : JSON.stringify(body),
  });
  const text = await response.text();
  return { status: response.status, headers: response.headers, body: text ? JSON.parse(text) : null };
}

describe('API', () => {
  test('GET /health', async () => {
    const res = await request('GET', '/health');
    assert.equal(res.status, 200);
    assert.equal(res.body.data.status, 'ok');
  });

  test('GET /tasks?done=false lists only pending tasks', async () => {
    const res = await request('GET', '/tasks?done=false');
    assert.equal(res.status, 200);
    assert.deepEqual(res.body.data.map((task) => task.id), [2, 3, 5]);
  });

  test('POST /tasks creates a task that can be read back', async () => {
    const created = await request('POST', '/tasks', { title: 'Test the API', userId: 1 });
    assert.equal(created.status, 201);
    assert.equal(created.body.data.title, 'Test the API');

    const read = await request('GET', `/tasks/${created.body.data.id}`);
    assert.equal(read.status, 200);
    assert.deepEqual(read.body.data, created.body.data);
  });

  test('PATCH then DELETE a task', async () => {
    const patched = await request('PATCH', '/tasks/3', { done: true });
    assert.equal(patched.status, 200);
    assert.equal(patched.body.data.done, true);

    const deleted = await request('DELETE', '/tasks/3');
    assert.equal(deleted.status, 204);
    assert.equal(deleted.body, null);

    assert.equal((await request('GET', '/tasks/3')).status, 404);
  });

  test('GET /users/:id/tasks', async () => {
    const res = await request('GET', '/users/2/tasks');
    assert.deepEqual(res.body.data.map((task) => task.id), [3, 4]);
    assert.equal((await request('GET', '/users/99/tasks')).status, 404);
  });

  test('validation errors come back as 400 with per-field details', async () => {
    const res = await request('POST', '/tasks', { userId: 'one' });
    assert.equal(res.status, 400);
    assert.deepEqual(res.body.error, {
      message: 'Invalid input',
      details: { title: 'is required', userId: 'must be a positive integer' },
    });
  });

  test('malformed JSON and non-object bodies are 400', async () => {
    assert.equal((await request('POST', '/tasks', '{"title":')).status, 400);
    assert.equal((await request('POST', '/tasks', '[1, 2]')).status, 400);
  });

  test('duplicate email is 409', async () => {
    const res = await request('POST', '/users', { name: 'Ana 2', email: 'ana@example.com' });
    assert.equal(res.status, 409);
  });

  test('invalid ids are 400, missing resources are 404', async () => {
    assert.equal((await request('GET', '/tasks/abc')).status, 400);
    assert.equal((await request('GET', '/tasks/%E0%A4%A')).status, 400);
    assert.equal((await request('GET', '/tasks/999')).status, 404);
  });

  test('unknown routes are 404, wrong methods are 405 with an Allow header', async () => {
    assert.equal((await request('GET', '/nope')).status, 404);

    const res = await request('PUT', '/tasks/1', { done: true });
    assert.equal(res.status, 405);
    assert.equal(res.headers.get('allow'), 'GET, PATCH, DELETE');
  });

  test('a body over the size limit is 413', async () => {
    const res = await request('POST', '/tasks', { title: 'x'.repeat(200 * 1024), userId: 1 });
    assert.equal(res.status, 413);
  });
});
