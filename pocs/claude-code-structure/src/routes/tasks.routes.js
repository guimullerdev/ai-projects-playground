import { created, noContent, ok } from '../lib/http.js';

// Routes only translate HTTP <-> service calls. Business rules live in services.
export function registerTaskRoutes(router, { tasks }) {
  router.get('/tasks', async ({ query }) => ok(await tasks.list(query)));
  router.get('/tasks/:id', async ({ params }) => ok(await tasks.getById(params.id)));
  router.post('/tasks', async ({ body }) => created(await tasks.create(body)));
  router.patch('/tasks/:id', async ({ params, body }) => ok(await tasks.update(params.id, body)));
  router.delete('/tasks/:id', async ({ params }) => {
    await tasks.remove(params.id);
    return noContent();
  });
}
