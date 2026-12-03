# Tasks API (POC)

REST API for tasks and users in plain Node.js (`node:http`), with no external
dependencies and an in-memory mock database. It is the example project for the
Claude Code project structure (see `README.md`).

Any coding agent reads this file (Claude Code, Codex, Cursor, Copilot).
`CLAUDE.md` imports it and only adds what is specific to Claude.

## Stack

- Node.js >= 20, ES Modules (`"type": "module"`)
- HTTP with `node:http` and a small router in `src/lib/router.js`
- Tests with `node:test` + `node:assert/strict`
- Database: in-memory mock (`src/db/mock-db.js`), loaded from `src/db/seed.js`

## Commands

```bash
npm start      # starts the API on http://localhost:3000 (PORT changes the port)
npm run dev    # same, reloading on save (node --watch)
npm test       # runs every test
```

Variables: `PORT` (default 3000) and `DB_LATENCY_MS` (simulated database latency, default 30).

## Architecture

A request always flows `route -> service -> db`:

```
src/
├── server.js            Starts the HTTP server (the only module with side effects)
├── app.js               Wires db -> services -> routes; handles errors and the response envelope
├── config.js            Reads environment variables
├── routes/              Translates HTTP <-> service calls. No business rules.
├── services/            Validation and business rules. Knows nothing about req/res.
├── db/                  Database mock (async API, like a real driver) + seed
└── lib/                 Router, HTTP helpers, domain errors, validation
```

- Services are factories (`createTasksService({ db, users })`): everything is
  injected, so tests build an isolated instance with `createMockDb()`.
- Services throw errors from `src/lib/errors.js`; only `app.js` turns them into HTTP statuses.
- Replacing the mock with a real database should only touch `src/db/`.

## Conventions

- Code, names, comments and docs in English.
- Named exports, no `export default`. Built-in modules with the `node:` prefix.
- Don't add dependencies without a clear need: the project is zero-deps on purpose.
- Every behavior change comes with a test; run `npm test` before calling it done.
