import {
  ConflictError,
  MethodNotAllowedError,
  NotFoundError,
  PayloadTooLargeError,
  ValidationError,
} from './lib/errors.js';
import { readJsonBody, sendJson } from './lib/http.js';
import { buildRouter } from './routes/index.js';
import { createTasksService } from './services/tasks.service.js';
import { createUsersService } from './services/users.service.js';

// The one place where domain errors become HTTP status codes.
const STATUS_BY_ERROR = [
  [ValidationError, 400],
  [NotFoundError, 404],
  [MethodNotAllowedError, 405],
  [ConflictError, 409],
  [PayloadTooLargeError, 413],
];

const statusOf = (error) => STATUS_BY_ERROR.find(([Type]) => error instanceof Type)?.[1] ?? 500;

const METHODS_WITH_BODY = new Set(['POST', 'PUT', 'PATCH']);

/**
 * Wires db -> services -> routes and returns a plain `(req, res)` handler for
 * node:http. Everything is injected, so each test can build an isolated app.
 */
export function createApp({ db, logger = console }) {
  const users = createUsersService({ db });
  const tasks = createTasksService({ db, users });
  const router = buildRouter({ users, tasks });

  return async function handleRequest(req, res) {
    const startedAt = performance.now();
    let status = 500;

    try {
      const url = new URL(req.url, 'http://localhost');
      const match = router.match(req.method, url.pathname);
      if (!match) throw new NotFoundError(`Route ${req.method} ${url.pathname} not found`);
      if (match.allowedMethods) {
        res.setHeader('allow', match.allowedMethods.join(', '));
        throw new MethodNotAllowedError(`Method ${req.method} not allowed on ${url.pathname}`);
      }

      const result = await match.handler({
        params: match.params,
        query: Object.fromEntries(url.searchParams),
        body: METHODS_WITH_BODY.has(req.method) ? await readJsonBody(req) : undefined,
      });
      status = result.status;
      sendJson(res, status, result.body);
    } catch (error) {
      status = statusOf(error);
      if (status === 500) {
        logger.error(error);
        // Never send internals (stack, file paths, driver messages) to the client.
        sendJson(res, 500, { error: { message: 'Internal server error' } });
      } else {
        sendJson(res, status, { error: { message: error.message, details: error.details } });
      }
    } finally {
      const ms = (performance.now() - startedAt).toFixed(1);
      logger.info(`${req.method} ${req.url} -> ${status} (${ms}ms)`);
    }
  };
}
