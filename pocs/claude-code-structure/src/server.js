// Entry point: the only module with side effects (opens a port, listens to signals).
import { createServer } from 'node:http';
import { createApp } from './app.js';
import { config } from './config.js';
import { createMockDb } from './db/mock-db.js';

const db = createMockDb({ latencyMs: config.dbLatencyMs });
const server = createServer(createApp({ db }));

server.listen(config.port, () => {
  console.info(`Tasks API on http://localhost:${config.port} (db latency ${config.dbLatencyMs}ms)`);
});

for (const signal of ['SIGINT', 'SIGTERM']) {
  process.on(signal, () => {
    console.info(`${signal} received, closing server`);
    server.close(() => process.exit(0));
    server.closeAllConnections();
  });
}
