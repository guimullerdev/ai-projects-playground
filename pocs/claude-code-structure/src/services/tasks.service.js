import { NotFoundError, ValidationError } from '../lib/errors.js';
import { boolean, id, parseBooleanParam, parseId, string, validate } from '../lib/validate.js';

const TABLE = 'tasks';

const createSchema = {
  title: string({ required: true, max: 200 }),
  userId: id({ required: true }),
  done: boolean(),
};

const updateSchema = {
  title: string({ max: 200 }),
  done: boolean(),
};

export function createTasksService({ db, users }) {
  async function getById(rawId) {
    const taskId = parseId(rawId);
    const task = await db.findById(TABLE, taskId);
    if (!task) throw new NotFoundError(`Task ${taskId} not found`);
    return task;
  }

  return {
    /** Optional filters come straight from the query string: ?userId=1&done=false */
    async list(filters = {}) {
      const where = {};
      if (filters.userId !== undefined) where.userId = parseId(filters.userId, 'userId');
      if (filters.done !== undefined) where.done = parseBooleanParam(filters.done, 'done');
      return db.findMany(TABLE, where);
    },

    getById,

    async listByUser(rawUserId) {
      const user = await users.getById(rawUserId); // 404 when the user doesn't exist
      return db.findMany(TABLE, { userId: user.id });
    },

    async create(input) {
      const data = validate(input, createSchema);
      // A missing user here is bad input (400), not a missing route resource (404).
      if (!(await users.exists(data.userId))) {
        throw new ValidationError('Invalid input', { userId: `user ${data.userId} does not exist` });
      }
      return db.insert(TABLE, { ...data, done: data.done ?? false });
    },

    async update(rawId, input) {
      const taskId = parseId(rawId);
      const changes = validate(input, updateSchema, { partial: true });
      const task = await db.update(TABLE, taskId, changes);
      if (!task) throw new NotFoundError(`Task ${taskId} not found`);
      return task;
    },

    async remove(rawId) {
      const taskId = parseId(rawId);
      const removed = await db.remove(TABLE, taskId);
      if (!removed) throw new NotFoundError(`Task ${taskId} not found`);
    },
  };
}
