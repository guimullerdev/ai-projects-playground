import { ValidationError } from './errors.js';

const isPlainObject = (value) =>
  value !== null && typeof value === 'object' && !Array.isArray(value);

/**
 * Checks `input` against `schema` and returns only the fields the schema
 * knows. Unknown fields (`id`, `createdAt`, ...) are dropped, which prevents
 * mass assignment. Every field error is reported at once in `details`.
 *
 * With `partial: true` (PATCH) required fields may be missing, but at least
 * one known field has to be present.
 */
export function validate(input, schema, { partial = false } = {}) {
  if (!isPlainObject(input)) throw new ValidationError('Body must be a JSON object');

  const errors = {};
  const value = {};
  for (const [field, rule] of Object.entries(schema)) {
    if (input[field] === undefined) {
      if (rule.required && !partial) errors[field] = 'is required';
      continue;
    }
    const problem = rule.check(input[field]);
    if (problem) errors[field] = problem;
    else value[field] = rule.parse ? rule.parse(input[field]) : input[field];
  }

  if (Object.keys(errors).length > 0) throw new ValidationError('Invalid input', errors);
  if (partial && Object.keys(value).length === 0) {
    throw new ValidationError(`Provide at least one of: ${Object.keys(schema).join(', ')}`);
  }
  return value;
}

// --- Field rules: each returns an error message, or null when valid. ---

export const string = ({ required = false, min = 1, max = 200, pattern, patternMessage } = {}) => ({
  required,
  check(value) {
    if (typeof value !== 'string') return 'must be a string';
    const trimmed = value.trim();
    if (trimmed.length < min) return `must have at least ${min} character(s)`;
    if (trimmed.length > max) return `must have at most ${max} characters`;
    if (pattern && !pattern.test(trimmed)) return patternMessage ?? 'has an invalid format';
    return null;
  },
  parse: (value) => value.trim(),
});

export const email = ({ required = false } = {}) => ({
  ...string({
    required,
    max: 254,
    pattern: /^[^\s@]+@[^\s@]+\.[^\s@]+$/,
    patternMessage: 'must be a valid email',
  }),
  parse: (value) => value.trim().toLowerCase(),
});

export const boolean = ({ required = false } = {}) => ({
  required,
  check: (value) => (typeof value === 'boolean' ? null : 'must be a boolean'),
});

export const id = ({ required = false } = {}) => ({
  required,
  check: (value) => (Number.isSafeInteger(value) && value > 0 ? null : 'must be a positive integer'),
});

// --- Values that arrive as strings (URL params, query string). ---

/** "42" -> 42. Anything else ("abc", "0", "1.5") is a ValidationError. */
export function parseId(raw, field = 'id') {
  const number = Number(raw);
  if (!/^\d+$/.test(String(raw)) || !Number.isSafeInteger(number) || number <= 0) {
    throw new ValidationError('Invalid input', { [field]: 'must be a positive integer' });
  }
  return number;
}

/** "true" -> true, "false" -> false. */
export function parseBooleanParam(raw, field) {
  if (raw === 'true') return true;
  if (raw === 'false') return false;
  throw new ValidationError('Invalid input', { [field]: 'must be "true" or "false"' });
}
