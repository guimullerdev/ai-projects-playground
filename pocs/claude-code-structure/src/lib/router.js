import { ValidationError } from './errors.js';

/**
 * Minimal Express-style router on top of node:http.
 *
 *   router.get('/tasks/:id', async ({ params, query, body }) => ok(...))
 *
 * `match()` returns `{ handler, params }`, `{ allowedMethods }` when the path
 * exists under another method (405), or `null` when nothing matches (404).
 */
export function createRouter() {
  const routes = [];

  const register = (method) => (path, handler) => {
    routes.push({ method, handler, ...compile(path) });
  };

  function match(method, pathname) {
    const allowedMethods = [];
    for (const route of routes) {
      const found = route.regex.exec(pathname);
      if (!found) continue;
      if (route.method !== method) {
        allowedMethods.push(route.method);
        continue;
      }
      const params = Object.fromEntries(route.keys.map((key, i) => [key, decode(found[i + 1])]));
      return { handler: route.handler, params };
    }
    return allowedMethods.length > 0 ? { allowedMethods } : null;
  }

  return {
    get: register('GET'),
    post: register('POST'),
    patch: register('PATCH'),
    delete: register('DELETE'),
    match,
  };
}

// "/users/:id/tasks" -> /^\/users\/([^/]+)\/tasks\/?$/ with keys ["id"]
function compile(path) {
  const keys = [];
  const pattern = path
    .split('/')
    .map((segment) => {
      if (!segment.startsWith(':')) return segment.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
      keys.push(segment.slice(1));
      return '([^/]+)';
    })
    .join('/');
  return { keys, regex: new RegExp(`^${pattern}/?$`) };
}

function decode(segment) {
  try {
    return decodeURIComponent(segment);
  } catch {
    throw new ValidationError('Malformed URL');
  }
}
