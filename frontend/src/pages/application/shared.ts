import { useOutletContext } from "react-router-dom";
import { describeReason } from "../../format";

export const FIELD_LABEL: Record<string, string> = {
  applicantName: "Applicant name", employer: "Employer", monthlyIncome: "Monthly income", monthlyDebtPayments: "Monthly debt payments",
  averageBalance: "Average balance", documentDate: "Document date", employmentStatus: "Employment status",
};
export const MONEY_FIELDS = new Set(["monthlyIncome", "monthlyDebtPayments", "averageBalance"]);
// What the documents service returns as "monthly income" depends on the document it came from (contract section 3).
export const INCOME_BASIS: Record<string, string> = {
  SALARY_SLIP: "gross monthly salary",
  BANK_STATEMENT: "net: median salary credit",
  INCOME_LETTER: "stated gross or average income",
};

// Everything the result pages read from a loaded application (one with an assessment).
export function derive(app: any) {
  const a = app.assessment;
  const dec = a.decisionResult;
  const meta = a.pipelineMeta ?? {};
  const stages = meta.stages ?? {};
  const threshold = typeof meta.confidenceThreshold === "number" ? meta.confidenceThreshold : 0.6;
  // The decision's own confidence repeats the real causes listed next to it, so that reason stays in the data, not on screen.
  const reasons = (meta.reviewReasons ?? [])
    .filter((c: string) => !c.startsWith("low_confidence:decision:"))
    .map((c: string) => ({ code: c, ...describeReason(c, threshold) }));
  const val = a.valuationResult;
  const doc = a.extractionResult;
  const dmg = a.damageResult;
  const def = a.defaultResult;
  const allWarnings: [string, string][] = [];
  for (const [label, r] of [["damage", dmg], ["documents", doc], ["valuation", val], ["default risk", def], ["decision", dec]] as [string, any][]) {
    for (const w of r?.warnings ?? []) allWarnings.push([label, w]);
  }
  return {
    a, dec, meta, stages, threshold, val, doc, dmg, def, allWarnings,
    urgent: reasons.filter((r: any) => r.urgent),
    routine: reasons.filter((r: any) => !r.urgent),
    docTypeByAsset: Object.fromEntries((doc?.documents ?? []).map((d: any) => [d.assetId, d.documentType])) as Record<string, string>,
    damageUnknown: stages.damage?.status !== "ok", // failed or skipped: the valuation ran with no damage items
    photos: (app.assets ?? []).filter((x: any) => x.type === "CAR_IMAGE") as any[],
    review: a.review ?? {},
    vehicle: `${app.vehicle.make ?? ""} ${app.vehicle.model ?? ""} ${app.vehicle.year ?? ""}`.trim(),
  };
}
export type View = ReturnType<typeof derive>;

export interface AppCtx {
  app: any;
  view: View;
  staff: boolean;
  reload: () => void;
}
export const useApp = () => useOutletContext<AppCtx>();
