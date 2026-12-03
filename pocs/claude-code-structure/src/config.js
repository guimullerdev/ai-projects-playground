// Runtime configuration, read once from the environment.
export const config = {
  port: Number(process.env.PORT ?? 3000),
  // Simulated round trip to the mock database, so the API behaves like one
  // talking to a real server. Tests build their own db with zero latency.
  dbLatencyMs: Number(process.env.DB_LATENCY_MS ?? 30),
};
