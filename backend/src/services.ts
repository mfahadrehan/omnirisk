import { randomUUID } from "node:crypto";
import { config } from "./config";

export type StageName = "damage" | "documents" | "valuation" | "defaultRisk" | "decision";
export type StageStatus = "ok" | "failed" | "skipped";

export interface CallError {
  code: string; // service error code from the contract (invalid_input, ...) or timeout / connection_error
  message: string;
  httpStatus: number | null;
}

export type CallResult =
  | { ok: true; data: Record<string, any>; ms: number; attempts: number; requestId: string }
  | { ok: false; error: CallError; ms: number; attempts: number; requestId: string };

const ENDPOINT: Record<StageName, { base: string; path: string }> = {
  damage: { base: config.ml.damage, path: "/v1/damage/detect" },
  documents: { base: config.ml.documents, path: "/v1/documents/extract" },
  valuation: { base: config.ml.market, path: "/v1/valuation/estimate" },
  defaultRisk: { base: config.ml.defaultRisk, path: "/v1/default-risk/predict" },
  decision: { base: config.ml.decision, path: "/v1/decision/assess" },
};

function isTimeout(err: unknown): boolean {
  const name = (err as { name?: string } | null)?.name;
  return name === "TimeoutError" || name === "AbortError";
}

function describe(err: unknown): string {
  const cause = (err as { cause?: { code?: string } } | null)?.cause;
  const msg = err instanceof Error ? err.message : String(err);
  return cause?.code ? `${cause.code} (${msg})` : msg;
}

// One call to a Python service. The backend generates the requestId (contract 1.2).
// Retry policy: ONE retry, only after a connection error or an HTTP 5xx. Timeouts and
// 4xx answers (for example 422 invalid_input) are not retried.
export async function callService(
  stage: StageName,
  payload: Record<string, unknown>,
  timeoutMs: number,
): Promise<CallResult> {
  const requestId = randomUUID();
  const url = ENDPOINT[stage].base + ENDPOINT[stage].path;
  const body = JSON.stringify({ requestId, ...payload });
  const started = Date.now();
  let lastError: CallError = { code: "internal_error", message: "no attempt made", httpStatus: null };

  for (let attempt = 1; attempt <= 2; attempt++) {
    try {
      const res = await fetch(url, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body,
        signal: AbortSignal.timeout(timeoutMs),
      });
      const text = await res.text();
      let json: Record<string, any> | null = null;
      try {
        const parsed: unknown = JSON.parse(text);
        json = parsed && typeof parsed === "object" ? (parsed as Record<string, any>) : null;
      } catch {
        json = null;
      }
      if (res.ok) {
        if (json) return { ok: true, data: json, ms: Date.now() - started, attempts: attempt, requestId };
        lastError = { code: "invalid_response", message: "service returned a non-JSON body", httpStatus: res.status };
        return { ok: false, error: lastError, ms: Date.now() - started, attempts: attempt, requestId };
      }
      lastError = {
        code: String(json?.error?.code ?? `http_${res.status}`),
        message: String(json?.error?.message ?? `HTTP ${res.status}`),
        httpStatus: res.status,
      };
      if (res.status >= 500 && attempt === 1) continue;
      return { ok: false, error: lastError, ms: Date.now() - started, attempts: attempt, requestId };
    } catch (err) {
      if (isTimeout(err)) {
        lastError = { code: "timeout", message: `no answer within ${timeoutMs} ms`, httpStatus: null };
        return { ok: false, error: lastError, ms: Date.now() - started, attempts: attempt, requestId };
      }
      lastError = { code: "connection_error", message: describe(err), httpStatus: null };
      if (attempt === 1) continue;
    }
  }
  return { ok: false, error: lastError, ms: Date.now() - started, attempts: 2, requestId };
}
