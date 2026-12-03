# Claude Code project structure (POC)

A hands-on example of the file structure Claude Code understands (`CLAUDE.md`,
`AGENTS.md`, `.mcp.json` and the `.claude/` folder), applied to a tasks API in
plain Node.js with no dependencies and an in-memory mock database.

## Running it

```bash
cd pocs/claude-code-structure
npm start        # http://localhost:3000
npm run dev      # reloads on save
npm test         # 30 tests (node:test)
```

`PORT` changes the port and `DB_LATENCY_MS` the simulated database latency
(default 30 ms). There is no `npm install`: you only need Node.js 20 or newer.

For Claude Code to load everything (settings, hooks, MCP, skills), open it
**inside this folder**: `cd pocs/claude-code-structure && claude`. Opened at the
repository root, it only reads the `CLAUDE.md` files here when it works on these files.

## Endpoints

| Method | Route              | What it does                                    |
| ------ | ------------------ | ----------------------------------------------- |
| GET    | `/health`          | API status                                      |
| GET    | `/users`           | Lists users                                     |
| GET    | `/users/:id`       | One user                                        |
| POST   | `/users`           | Creates a user `{ name, email }` (unique email) |
| GET    | `/users/:id/tasks` | A user's tasks                                  |
| GET    | `/tasks`           | Lists tasks; filters `?done=false&userId=1`     |
| GET    | `/tasks/:id`       | One task                                        |
| POST   | `/tasks`           | Creates a task `{ title, userId, done? }`       |
| PATCH  | `/tasks/:id`       | Updates `title` and/or `done`                   |
| DELETE | `/tasks/:id`       | Deletes a task                                  |

Responses use the envelope `{ "data": ... }` or `{ "error": { "message", "details" } }`.

```bash
curl -s 'localhost:3000/tasks?done=false'
curl -s -X POST localhost:3000/tasks -H 'content-type: application/json' \
  -d '{"title":"Learn about hooks","userId":1}'
curl -s -X PATCH localhost:3000/tasks/2 -H 'content-type: application/json' -d '{"done":true}'
```

The database starts with 3 users and 5 tasks (`src/db/seed.js`) and goes back
to that initial state every time the server restarts.

## Structure

```
claude-code-structure/
├── CLAUDE.md                 Memory: imports AGENTS.md and adds what is Claude-only
├── CLAUDE.local.md           Personal preferences (in .gitignore)
├── AGENTS.md                 Overview, commands and conventions for any agent
├── .mcp.json                 Project MCP servers (context7, GitHub)
├── .claude/
│   ├── settings.json         Permissions, environment variables and hooks (versioned)
│   ├── settings.local.json   Local overrides: port 3001, latency 0 (in .gitignore)
│   ├── rules/
│   │   ├── code-style.md     Applies to src/ and tests/
│   │   ├── testing.md        Applies to tests/ and services
│   │   └── api-conventions.md  Envelope, HTTP statuses, role of each layer
│   ├── skills/
│   │   └── new-resource/
│   │       ├── SKILL.md      Step by step to add a CRUD resource (/new-resource)
│   │       └── template.md   Service and routes skeletons
│   ├── agents/
│   │   ├── code-reviewer.md     Reviews the diff against the rules (Sonnet)
│   │   └── security-auditor.md  Audits input, errors and secrets, read-only (Opus)
│   ├── hooks/
│   │   └── validate-bash.sh  Blocks rm -rf on root paths, force push, curl | sh, reading .env
│   └── worktrees/            Created by Claude Code when it uses worktrees (in .gitignore)
├── src/
│   ├── server.js             Starts the HTTP server
│   ├── app.js                Wires db -> services -> routes; turns errors into HTTP statuses
│   ├── config.js             PORT and DB_LATENCY_MS
│   ├── routes/               HTTP <-> service, no business rules
│   ├── services/             Validation and rules (users, tasks)
│   ├── db/                   mock-db.js (async in-memory API) and seed.js
│   └── lib/                  Router, HTTP helpers, errors, validation
└── tests/                    mock-db, services and HTTP contract
```

### What each part shows

- **`CLAUDE.md` + `AGENTS.md`**: the shared content lives in `AGENTS.md` (read by
  Codex, Cursor, Copilot) and `CLAUDE.md` does `@AGENTS.md` to avoid duplication.
- **`rules/`**: each rule has `paths:` in its frontmatter, so it only enters the
  context when Claude works on files under those paths.
- **`skills/`**: the `new-resource` skill kicks in when you ask for something like
  "create a projects CRUD", and also runs as `/new-resource projects`. The
  infographic uses `deploy` as its example; here it's a CRUD resource because the
  POC has nothing to deploy.
- **`agents/`**: each subagent has its own tools and model and runs in an
  isolated context. `security-auditor` has neither `Bash` nor `Edit`.
- **`hooks/`**: `settings.json` wires the script to the `PreToolUse` event for
  `Bash`. Exit code 2 blocks the command and shows the reason to Claude. It uses
  `jq` when available, otherwise Node.
- **`.mcp.json`**: the GitHub token comes from `${GITHUB_TOKEN}`, never from the
  file. Claude Code asks for approval before using project MCP servers.

### Mock database

`src/db/mock-db.js` behaves like a real driver: `async` methods (`findMany`,
`findById`, `findOne`, `insert`, `update`, `remove`), configurable latency, and
copies of the records on the way in and out, so nobody changes the database by
mutating a returned object. Services receive the `db` as a parameter, so swapping
it for SQLite or Postgres only touches `src/db/`.
