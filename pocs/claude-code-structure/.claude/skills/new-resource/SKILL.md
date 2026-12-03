---
name: new-resource
description: Adds a new CRUD resource to this API (table in the mock DB seed, service, routes, app wiring and tests) following the route -> service -> db pattern. Use when asked for a "new resource", "new endpoint", "CRUD for X", "add /projects to the API" or /new-resource.
---

# New CRUD resource

Expected argument: the resource name in plural (e.g. `projects`). If it's missing,
ask for the name and the fields before starting.

The code skeletons are in [template.md](template.md). Follow them and only adjust
the resource's fields and rules.

## Steps

1. **Seed**: add the table to `src/db/seed.js` with 2 or 3 records
   (`id`, fields, `createdAt`, `updatedAt`). Without a seed table, the mock DB
   doesn't know the resource.
2. **Service**: create `src/services/<resource>.service.js` from the template.
   Define a create schema and an update schema with the validators from
   `src/lib/validate.js`. Foreign keys are checked by the owning resource's
   service (like `users.exists()` in `tasks.service.js`).
3. **Routes**: create `src/routes/<resource>.routes.js`. Only service calls
   wrapped in `ok()`, `created()` or `noContent()`.
4. **Wiring**: instantiate the service in `src/app.js` and register the routes
   in `src/routes/index.js`.
5. **Tests**: rules in `tests/services.test.js` (valid create, missing required
   field, not found) and at least one HTTP flow in `tests/api.test.js`
   (`POST` 201 and `GET /:id` 404).
6. **Docs**: add the endpoints to the table in `README.md`.
7. Run `npm test` and show the result.

## Don't

- Put business rules in the route.
- Pass the whole body to `db.insert`: always pass what `validate()` returns.
- Pick HTTP statuses in the service: throw `ValidationError`, `NotFoundError` or
  `ConflictError` and let `app.js` convert them.
