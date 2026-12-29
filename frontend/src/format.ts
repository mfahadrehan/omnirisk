export const fmtPKR = (v: unknown): string | null =>
  typeof v === "number" ? `PKR ${Math.round(v).toLocaleString("en-US")}` : null;
export const pct = (v: unknown, digits = 1): string => (typeof v === "number" ? `${(v * 100).toFixed(digits)}%` : "n/a");
export const num = (v: unknown, digits = 2): string => (typeof v === "number" ? v.toFixed(digits) : "n/a");

export const STAGE_LABEL: Record<string, string> = {
  damage: "damage detection",
  documents: "document extraction",
  valuation: "market valuation",
  defaultRisk: "default-risk model",
  decision: "decision",
};

export const STATUS_LABEL: Record<string, string> = {
  DRAFT: "Draft",
  PROCESSING: "Processing",
  PENDING_REVIEW: "Waiting for human review",
  APPROVED: "Approved",
  REJECTED: "Rejected",
};

// Turns the backend's review reason codes into plain language. "Urgent" = anything except the routine policy check.
export function describeReason(code: string, threshold = 0.6): { text: string; urgent: boolean } {
  const [kind, stage, value] = code.split(":");
  const label = STAGE_LABEL[stage ?? ""] ?? stage;
  switch (kind) {
    case "human_final_check_policy":
      return { text: "Routine check: every decision is confirmed by a human before it is final.", urgent: false };
    case "decision_service_flagged_review":
      return { text: "The decision service flagged this case for review.", urgent: true };
    case "recommendation_review":
      return { text: "The system's recommendation is REVIEW, so there is no automatic APPROVE or REJECT.", urgent: true };
    case "stage_failed":
      return { text: `The ${label} stage failed.`, urgent: true };
    case "stage_skipped":
      return { text: `The ${label} stage was skipped (missing input).`, urgent: true };
    case "low_confidence":
      return { text: `Low confidence in ${label} (${value}, below the ${threshold} threshold).`, urgent: true };
    default:
      return { text: code, urgent: true };
  }
}

export type Kind = "ok" | "warn" | "bad" | "info" | "neutral";
export const STATUS_KIND: Record<string, Kind> = { PENDING_REVIEW: "warn", APPROVED: "ok", REJECTED: "bad", DRAFT: "neutral", PROCESSING: "info" };
export const REC_KIND: Record<string, Kind> = { APPROVE: "ok", REVIEW: "warn", REJECT: "bad" };
