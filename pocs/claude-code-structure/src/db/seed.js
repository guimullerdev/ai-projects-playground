// Initial data for the mock database, loaded on startup and on reset().
// Each key is a table; each table needs a numeric `id` per row.
const at = (day) => `2026-11-${String(day).padStart(2, '0')}T12:00:00.000Z`;

export const seed = {
  users: [
    { id: 1, name: 'Ana Souza', email: 'ana@example.com', createdAt: at(1), updatedAt: at(1) },
    { id: 2, name: 'Bruno Lima', email: 'bruno@example.com', createdAt: at(2), updatedAt: at(2) },
    { id: 3, name: 'Carla Dias', email: 'carla@example.com', createdAt: at(3), updatedAt: at(3) },
  ],
  tasks: [
    { id: 1, userId: 1, title: 'Write the CLAUDE.md', done: true, createdAt: at(4), updatedAt: at(5) },
    { id: 2, userId: 1, title: 'Split rules into .claude/rules', done: false, createdAt: at(4), updatedAt: at(4) },
    { id: 3, userId: 2, title: 'Create the validate-bash.sh hook', done: false, createdAt: at(6), updatedAt: at(6) },
    { id: 4, userId: 2, title: 'Review the PR with code-reviewer', done: true, createdAt: at(7), updatedAt: at(9) },
    { id: 5, userId: 3, title: 'Audit the API with security-auditor', done: false, createdAt: at(8), updatedAt: at(8) },
  ],
};
