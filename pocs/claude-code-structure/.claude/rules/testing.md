---
paths:
  - "tests/**/*.js"
  - "src/services/**/*.js"
---

# Testing

- Built-in runner: `node:test` (`describe`, `test`, `beforeEach`) + `node:assert/strict`.
- Every test uses a fresh database: `createMockDb()` (zero latency by default).
  Never rely on state left behind by another test.
- Business rules are tested on the service, calling it directly (`tests/services.test.js`).
- The HTTP contract (statuses, envelope, parsing) is tested in `tests/api.test.js`,
  with the real server on port 0 and `fetch`.
- For errors, check the type/status *and* the field in `details`, not just the message.
- Fixing a bug? Write the failing test first, then the fix.
- `npm test` must pass before the task counts as done.
