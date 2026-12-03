---
paths:
  - "src/**/*.js"
  - "tests/**/*.js"
---

# Code style

- ES Modules with named exports. No `export default`, no `require`.
- Built-in modules always with the prefix: `node:http`, `node:test`, `node:assert/strict`.
- `async/await` instead of callbacks or chained `.then()`.
- Kebab-case file names that state their role: `tasks.service.js`, `tasks.routes.js`.
- Dependencies come in as parameters (`createXService({ db })`), not as imported
  singletons. That keeps everything testable without module mocks.
- Comments only when they explain *why*; the *what* belongs in the name.
- No external dependencies. If something seems to need one, ask first.
