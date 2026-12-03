import { PayloadTooLargeError, ValidationError } from './errors.js';

const MAX_BODY_BYTES = 100 * 1024;

/** Reads and parses a JSON request body. An empty body becomes `{}`. */
export async function readJsonBody(req) {
  const chunks = [];
  let size = 0;
  for await (const chunk of req) {
    size += chunk.length;
    if (size > MAX_BODY_BYTES) {
      throw new PayloadTooLargeError(`Body larger than ${MAX_BODY_BYTES} bytes`);
    }
    chunks.push(chunk);
  }
  if (chunks.length === 0) return {};

  try {
    return JSON.parse(Buffer.concat(chunks).toString('utf8'));
  } catch {
    throw new ValidationError('Body must be valid JSON');
  }
}

export function sendJson(res, status, body) {
  if (body === undefined) {
    res.writeHead(status).end();
    return;
  }
  const payload = JSON.stringify(body);
  res
    .writeHead(status, {
      'content-type': 'application/json; charset=utf-8',
      'content-length': Buffer.byteLength(payload),
    })
    .end(payload);
}

// Route handlers return one of these instead of touching `res` directly,
// which keeps them small and keeps the response envelope in one place.
export const ok = (data) => ({ status: 200, body: { data } });
export const created = (data) => ({ status: 201, body: { data } });
export const noContent = () => ({ status: 204 });
