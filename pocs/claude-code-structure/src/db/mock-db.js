import { setTimeout as sleep } from 'node:timers/promises';
import { seed } from './seed.js';

const clone = (row) => structuredClone(row);
const matches = (row, where) => Object.entries(where).every(([key, value]) => row[key] === value);

/**
 * In-memory stand-in for a real database.
 *
 * - The async API and optional latency mimic a network round trip, so the
 *   services are written exactly as they would be against a real driver.
 *   Moving to Postgres/SQLite later only touches this folder.
 * - Rows are cloned on the way in and out, so callers can never change stored
 *   data by mutating an object they got back (a real database guarantees the
 *   same thing).
 * - Each instance owns its data: tests create a fresh one per test.
 */
export function createMockDb({ data = seed, latencyMs = 0 } = {}) {
  let tables;
  let lastIds;

  /** Drops every change and goes back to the initial data. */
  function reset() {
    tables = new Map();
    lastIds = new Map();
    for (const [name, rows] of Object.entries(data)) {
      tables.set(name, new Map(rows.map((row) => [row.id, clone(row)])));
      lastIds.set(name, Math.max(0, ...rows.map((row) => row.id)));
    }
  }

  function table(name) {
    const rows = tables.get(name);
    if (!rows) throw new Error(`Unknown table "${name}"`);
    return rows;
  }

  const roundTrip = () => (latencyMs > 0 ? sleep(latencyMs) : Promise.resolve());

  reset();

  return {
    reset,

    async findMany(name, where = {}) {
      await roundTrip();
      return [...table(name).values()].filter((row) => matches(row, where)).map(clone);
    },

    async findOne(name, where) {
      await roundTrip();
      const row = [...table(name).values()].find((candidate) => matches(candidate, where));
      return row ? clone(row) : null;
    },

    async findById(name, id) {
      await roundTrip();
      const row = table(name).get(id);
      return row ? clone(row) : null;
    },

    async insert(name, values) {
      await roundTrip();
      const rows = table(name);
      const id = lastIds.get(name) + 1;
      lastIds.set(name, id);
      const now = new Date().toISOString();
      // `id` first for readable output; assigned again last so values can't override it.
      const row = Object.assign({ id }, clone(values), { id, createdAt: now, updatedAt: now });
      rows.set(id, row);
      return clone(row);
    },

    /** Merges `changes` into the row. Returns null when the id doesn't exist. */
    async update(name, id, changes) {
      await roundTrip();
      const rows = table(name);
      const current = rows.get(id);
      if (!current) return null;
      const row = {
        ...current,
        ...clone(changes),
        id,
        createdAt: current.createdAt,
        updatedAt: new Date().toISOString(),
      };
      rows.set(id, row);
      return clone(row);
    },

    /** Returns true when a row was removed. */
    async remove(name, id) {
      await roundTrip();
      return table(name).delete(id);
    },
  };
}
