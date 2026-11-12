import multer from "multer";
import { config } from "./config";

// Files are held in memory first so their real type can be checked from the first
// bytes (not the client's declared type) BEFORE anything is written to disk.
export const uploadMiddleware = multer({
  storage: multer.memoryStorage(),
  limits: {
    fileSize: config.limits.maxImageBytes,
    files: config.limits.maxPhotos + config.limits.maxDocuments,
    fields: 20,
  },
}).fields([
  { name: "photos", maxCount: config.limits.maxPhotos },
  { name: "documents", maxCount: config.limits.maxDocuments },
]);

export type DetectedType = "jpeg" | "png" | "pdf";

export const MIME: Record<DetectedType, string> = {
  jpeg: "image/jpeg",
  png: "image/png",
  pdf: "application/pdf",
};

// The stored extension comes from the detected type, never from the client's file name.
export const EXT: Record<DetectedType, string> = { jpeg: ".jpg", png: ".png", pdf: ".pdf" };

export function detectFileType(buf: Buffer): DetectedType | null {
  if (buf.length >= 3 && buf[0] === 0xff && buf[1] === 0xd8 && buf[2] === 0xff) return "jpeg";
  if (
    buf.length >= 8 &&
    buf.subarray(0, 8).equals(Buffer.from([0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a]))
  ) {
    return "png";
  }
  if (buf.length >= 5 && buf.subarray(0, 5).toString("latin1") === "%PDF-") return "pdf";
  return null;
}
