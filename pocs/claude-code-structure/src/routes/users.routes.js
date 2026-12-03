import { created, ok } from '../lib/http.js';

// Routes only translate HTTP <-> service calls. Business rules live in services.
export function registerUserRoutes(router, { users, tasks }) {
  router.get('/users', async () => ok(await users.list()));
  router.get('/users/:id', async ({ params }) => ok(await users.getById(params.id)));
  router.post('/users', async ({ body }) => created(await users.create(body)));
  router.get('/users/:id/tasks', async ({ params }) => ok(await tasks.listByUser(params.id)));
}
