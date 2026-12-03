import { ok } from '../lib/http.js';

export function registerHealthRoutes(router) {
  router.get('/health', async () =>
    ok({ status: 'ok', uptimeSeconds: Math.round(process.uptime()) }),
  );
}
