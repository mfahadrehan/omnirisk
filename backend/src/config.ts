import dotenv from "dotenv";
import path from "node:path";

dotenv.config();

const port = Number(process.env.PORT) || 4000;

// The JWT signing secret must come from .env (never from code). The server refuses to start without it.
function requireJwtSecret(): string {
  const secret = (process.env.JWT_SECRET ?? "").trim();
  if (secret.length < 32) {
    throw new Error("JWT_SECRET is missing or shorter than 32 characters. Set it in backend/.env (never commit it).");
  }
  return secret;
}

export const config = {
  port,
  nodeEnv: process.env.NODE_ENV ?? "development",
  // Where uploaded files are stored (backend/uploads by default; works from src/ and dist/).
  uploadDir: process.env.UPLOAD_DIR
    ? path.resolve(process.env.UPLOAD_DIR)
    : path.resolve(__dirname, "..", "uploads"),
  // The Python services download files from this base URL (contract section 1.3).
  publicBaseUrl: (process.env.PUBLIC_BASE_URL ?? `http://localhost:${port}`).replace(/\/$/, ""),
  // Python services (contract section 1.1). Defaults are the local development ports.
  ml: {
    damage: (process.env.ML_DAMAGE_URL ?? "http://localhost:8001").replace(/\/$/, ""),
    documents: (process.env.ML_DOCUMENTS_URL ?? "http://localhost:8002").replace(/\/$/, ""),
    defaultRisk: (process.env.ML_DEFAULT_RISK_URL ?? "http://localhost:8003").replace(/\/$/, ""),
    decision: (process.env.ML_DECISION_URL ?? "http://localhost:8004").replace(/\/$/, ""),
    market: (process.env.ML_MARKET_URL ?? "http://localhost:8005").replace(/\/$/, ""),
  },
  // Contract section 1.7: per-call timeout 30 s (decision 60 s) and review threshold 0.6.
  // Both are PLACEHOLDERS in the contract, not measured values.
  timeoutsMs: {
    default: Number(process.env.ML_TIMEOUT_MS) || 30_000,
    decision: Number(process.env.ML_DECISION_TIMEOUT_MS) || 60_000,
  },
  // Authentication (prototype level, not production hardening). Admin seed values are read by
  // scripts/seed-admin.ts only, not by the server.
  auth: {
    jwtSecret: requireJwtSecret(),
    jwtExpiresIn: (process.env.JWT_EXPIRES_IN ?? "").trim() || "8h",
    bcryptRounds: 10, // design constant
    loginMaxAttempts: Number(process.env.LOGIN_MAX_ATTEMPTS) || 10, // per IP per window, placeholder
    loginWindowMs: 15 * 60 * 1000, // placeholder
  },
  confidenceThreshold: Number(process.env.CONFIDENCE_THRESHOLD) || 0.6,
  // Policy (contract 0.7): a human checks EVERY decision before it is final. Set HUMAN_FINAL_CHECK=false
  // to get only the safety-net rules of contract section 1.7.
  humanFinalCheck: (process.env.HUMAN_FINAL_CHECK ?? "true").trim().toLowerCase() !== "false",
  // Design constants that mirror the Python services' own limits (damage 1-10 images, 15 MB;
  // documents 1-5 files, 10 MB). Not measured values.
  limits: {
    maxPhotos: 10,
    maxDocuments: 5,
    maxImageBytes: 15 * 1024 * 1024,
    maxDocumentBytes: 10 * 1024 * 1024,
  },
};
