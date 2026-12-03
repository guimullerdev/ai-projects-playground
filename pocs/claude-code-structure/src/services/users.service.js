import { ConflictError, NotFoundError } from '../lib/errors.js';
import { email, parseId, string, validate } from '../lib/validate.js';

const TABLE = 'users';

const createSchema = {
  name: string({ required: true, max: 100 }),
  email: email({ required: true }),
};

export function createUsersService({ db }) {
  async function getById(rawId) {
    const id = parseId(rawId);
    const user = await db.findById(TABLE, id);
    if (!user) throw new NotFoundError(`User ${id} not found`);
    return user;
  }

  return {
    list: () => db.findMany(TABLE),

    getById,

    /** Used by other services to check foreign keys without a 404. */
    async exists(id) {
      return (await db.findById(TABLE, id)) !== null;
    },

    async create(input) {
      const data = validate(input, createSchema);
      // Friendly error for the common case. A real database would also need a
      // UNIQUE index: two concurrent requests can both pass this check.
      if (await db.findOne(TABLE, { email: data.email })) {
        throw new ConflictError(`Email ${data.email} is already in use`);
      }
      return db.insert(TABLE, data);
    },
  };
}
