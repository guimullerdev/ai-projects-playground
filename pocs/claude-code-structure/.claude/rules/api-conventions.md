---
paths:
  - "src/routes/**/*.js"
  - "src/services/**/*.js"
  - "src/app.js"
---

# API conventions

## Routes and resources

- Plural resources: `/users`, `/tasks`, `/users/:id/tasks`.
- `GET` lists/reads, `POST` creates, `PATCH` partially updates, `DELETE` removes.
- Filters go in the query string (`/tasks?done=false&userId=1`).
- IDs are positive integers.

## Response envelope

```json
{ "data": { ... } }
{ "error": { "message": "Invalid input", "details": { "title": "is required" } } }
```

Use `ok()`, `created()` and `noContent()` from `src/lib/http.js` in routes.

## HTTP statuses

| Situation                     | Error thrown by the service | Status |
| ----------------------------- | --------------------------- | ------ |
| Invalid input / broken JSON   | `ValidationError`           | 400    |
| Resource doesn't exist        | `NotFoundError`             | 404    |
| Method not supported on route | `MethodNotAllowedError`     | 405    |
| Conflict (e.g. email in use)  | `ConflictError`             | 409    |
| Body too large                | `PayloadTooLargeError`      | 413    |
| Any other error               | —                           | 500    |

## Layers

- **Routes** only translate HTTP into service calls. No business-rule `if`s.
- **Services** validate input with `validate()` from `src/lib/validate.js`, which
  only accepts the schema's fields (prevents *mass assignment* of `id`, `createdAt`, etc.).
- Services never receive `req`/`res` and never pick HTTP statuses: they throw domain errors.
- A 500 never exposes the original message; `app.js` logs it and sends a generic one.
