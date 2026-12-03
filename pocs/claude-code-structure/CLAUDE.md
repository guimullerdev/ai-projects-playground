# CLAUDE.md

@AGENTS.md

## Claude Code specifics

The content above (imported from `AGENTS.md`) applies to any agent. This section
only covers what Claude Code uses on top of it:

- **Topic rules** in `.claude/rules/`: loaded when you work on the files covered
  by each rule's `paths:` (code style, tests, API conventions).
- **Skill** `new-resource` in `.claude/skills/`: use it to add a new CRUD resource
  (seed, service, routes, tests) following the project's pattern. Also runs as `/new-resource`.
- **Subagents** in `.claude/agents/`: `code-reviewer` after implementing something,
  `security-auditor` when touching request parsing, validation or error handling.
- **Hook** `.claude/hooks/validate-bash.sh` blocks dangerous commands
  (`rm -rf` on a root path, force push, `curl | sh`, reading `.env`). If it blocks
  something, don't try to work around it: explain why and ask the user.

## How to work here

- Before editing, read the route, the service and the test of the resource involved.
- If an API behavior changes, update the endpoints table in `README.md`.
- When done, run `npm test` and show the result; never say it passed without running it.
