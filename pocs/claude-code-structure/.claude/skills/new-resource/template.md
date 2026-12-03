# Resource templates

Replace `projects`/`Project` with the resource name and the fields with the real ones.

## `src/services/projects.service.js`

```js
import { NotFoundError } from '../lib/errors.js';
import { parseId, string, validate } from '../lib/validate.js';

const TABLE = 'projects';

const createSchema = {
  name: string({ required: true, max: 100 }),
};

const updateSchema = {
  name: string({ max: 100 }),
};

export function createProjectsService({ db }) {
  async function getById(rawId) {
    const id = parseId(rawId);
    const project = await db.findById(TABLE, id);
    if (!project) throw new NotFoundError(`Project ${id} not found`);
    return project;
  }

  return {
    list: () => db.findMany(TABLE),
    getById,

    async create(input) {
      const data = validate(input, createSchema);
      return db.insert(TABLE, data);
    },

    async update(rawId, input) {
      const id = parseId(rawId);
      const changes = validate(input, updateSchema, { partial: true });
      const project = await db.update(TABLE, id, changes);
      if (!project) throw new NotFoundError(`Project ${id} not found`);
      return project;
    },

    async remove(rawId) {
      const id = parseId(rawId);
      const removed = await db.remove(TABLE, id);
      if (!removed) throw new NotFoundError(`Project ${id} not found`);
    },
  };
}
```

## `src/routes/projects.routes.js`

```js
import { created, noContent, ok } from '../lib/http.js';

export function registerProjectRoutes(router, { projects }) {
  router.get('/projects', async () => ok(await projects.list()));
  router.get('/projects/:id', async ({ params }) => ok(await projects.getById(params.id)));
  router.post('/projects', async ({ body }) => created(await projects.create(body)));
  router.patch('/projects/:id', async ({ params, body }) => ok(await projects.update(params.id, body)));
  router.delete('/projects/:id', async ({ params }) => {
    await projects.remove(params.id);
    return noContent();
  });
}
```

## Wiring

```js
// src/app.js
const projects = createProjectsService({ db });
const router = buildRouter({ users, tasks, projects });

// src/routes/index.js
registerProjectRoutes(router, services);
```
