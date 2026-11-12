import type { ErrorRequestHandler, RequestHandler } from "express";
import { MulterError } from "multer";

// Backend error shape, same idea as the services' contract shape (section 1.7).
export class HttpError extends Error {
  constructor(
    public status: number,
    public code: string,
    message: string,
  ) {
    super(message);
  }
}

export const notFound: RequestHandler = (_req, res) => {
  res.status(404).json({ error: { code: "not_found", message: "route not found" } });
};

export const errorHandler: ErrorRequestHandler = (err, _req, res, _next) => {
  if (err instanceof HttpError) {
    res.status(err.status).json({ error: { code: err.code, message: err.message } });
    return;
  }
  if (err instanceof MulterError) {
    const tooBig = err.code === "LIMIT_FILE_SIZE";
    const message =
      err.code === "LIMIT_UNEXPECTED_FILE"
        ? "unexpected or too many files: use the fields 'photos' (max 10) and 'documents' (max 5)"
        : tooBig
          ? "a file is larger than the allowed size"
          : err.message;
    res
      .status(tooBig ? 413 : 422)
      .json({ error: { code: tooBig ? "file_too_large" : "invalid_input", message } });
    return;
  }
  // Malformed JSON and similar client errors raised by Express itself.
  const status = (err as { status?: unknown })?.status;
  if (typeof status === "number" && status >= 400 && status < 500) {
    res.status(status).json({
      error: { code: "invalid_input", message: err instanceof Error ? err.message : "bad request" },
    });
    return;
  }
  console.error(err);
  res.status(500).json({ error: { code: "internal_error", message: "unexpected server error" } });
};
