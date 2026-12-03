// Domain errors. Services throw them to say *what* went wrong; app.js is the
// only place that turns them into HTTP status codes.
export class AppError extends Error {
  constructor(message, details) {
    super(message);
    this.name = new.target.name;
    this.details = details;
  }
}

export class ValidationError extends AppError {}
export class NotFoundError extends AppError {}
export class ConflictError extends AppError {}

// Raised by the HTTP layer itself (router, body parser), never by services.
export class MethodNotAllowedError extends AppError {}
export class PayloadTooLargeError extends AppError {}
