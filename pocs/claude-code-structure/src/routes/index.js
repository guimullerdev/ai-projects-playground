import { createRouter } from '../lib/router.js';
import { registerHealthRoutes } from './health.routes.js';
import { registerTaskRoutes } from './tasks.routes.js';
import { registerUserRoutes } from './users.routes.js';

/** Builds the router with every route of the API. */
export function buildRouter(services) {
  const router = createRouter();
  registerHealthRoutes(router);
  registerUserRoutes(router, services);
  registerTaskRoutes(router, services);
  return router;
}
