import { Prisma } from "@prisma/client";
import { prisma } from "./db";
import { config } from "./config";
import { HttpError } from "./http";
import { profileSchema } from "./schemas";
import { callService, type CallError, type CallResult, type StageName, type StageStatus } from "./services";

// Service answers are read by the contract's field names. They are typed loosely on purpose:
// the contract (docs/api-contract.md) is the schema, and every field is read defensively.
type Obj = Record<string, any>;

interface Outcome {
  status: StageStatus;
  data: Obj | null;
  error: CallError | null;
  ms: number | null;
  attempts: number;
  requestId: string | null;
  note: string | null;
}

const fromCall = (r: CallResult): Outcome =>
  r.ok
    ? { status: "ok", data: r.data, error: null, ms: r.ms, attempts: r.attempts, requestId: r.requestId, note: null }
    : { status: "failed", data: null, error: r.error, ms: r.ms, attempts: r.attempts, requestId: r.requestId, note: null };

const skipped = (note: string): Outcome => ({
  status: "skipped", data: null, error: null, ms: null, attempts: 0, requestId: null, note,
});

const num = (v: unknown): number | null => (typeof v === "number" && Number.isFinite(v) ? v : null);

// Prisma needs DbNull (SQL NULL) for an empty Json column, and plain JSON otherwise.
const toJson = (v: unknown): Prisma.InputJsonValue | typeof Prisma.DbNull =>
  v === null || v === undefined ? Prisma.DbNull : (JSON.parse(JSON.stringify(v)) as Prisma.InputJsonValue);

const RECOMMENDATIONS = ["APPROVE", "REVIEW", "REJECT"] as const;
type Rec = (typeof RECOMMENDATIONS)[number];

interface DamageItem { label: string; part: string | null; severity: string }

function normalizePart(raw: unknown): string | null {
  if (typeof raw !== "string" || !raw) return null;
  return raw
    .replace("_left_", "_")
    .replace("_right_", "_")
    .replace(/^left_/, "")
    .replace(/^right_/, "");
}

// SIMPLIFICATION (decision "A"): the valuation service prices every damage item it receives, so
// sending the same physical damage from several photos would count it twice. Only the detections
// of the ONE photo with the most detections are sent to the valuation (tie: higher image
// confidence, then the first photo). Damage visible only in other photos is not priced, which
// biases the valuation upward. The decision service still gets the damage service's own summary.
function pickDamageItems(damage: Outcome): { items: DamageItem[]; note: string | null; assetId: string | null } {
  if (damage.status !== "ok" || !damage.data) {
    return { items: [], note: `damage_${damage.status}: valuation priced with no damage items`, assetId: null };
  }
  const images: Obj[] = Array.isArray(damage.data.images) ? damage.data.images : [];
  let best: Obj | null = null;
  for (const img of images) {
    const n = Array.isArray(img.detections) ? img.detections.length : 0;
    const bn = best && Array.isArray(best.detections) ? best.detections.length : -1;
    const c = num(img.confidence) ?? 0;
    const bc = best ? (num(best.confidence) ?? 0) : -1;
    if (best === null || n > bn || (n === bn && c > bc)) best = img;
  }
  if (!best) return { items: [], note: null, assetId: null };
  const items: DamageItem[] = (Array.isArray(best.detections) ? best.detections : []).map((d: Obj) => ({
    label: String(d.label),
    part: normalizePart(d.part),
    severity: String(d.severity),
  }));
  return { items, note: `damage items taken from photo ${String(best.assetId)} (1 of ${images.length} photo(s))`, assetId: String(best.assetId) };
}

export async function runAssessment(applicationId: string) {
  const application = await prisma.application.findUnique({
    where: { id: applicationId },
    include: { assets: true, assessment: true },
  });
  if (!application) throw new HttpError(404, "not_found", "application not found");
  if (application.status === "PROCESSING") {
    throw new HttpError(409, "conflict", "this application is already being assessed");
  }
  if (application.assessment?.reviewedAt) {
    throw new HttpError(409, "conflict", "this application has already been reviewed by a human");
  }
  const photos = application.assets.filter((a) => a.type === "CAR_IMAGE");
  const documents = application.assets.filter((a) => a.type === "DOCUMENT");
  if (photos.length + documents.length === 0) {
    throw new HttpError(422, "invalid_input", "upload at least one photo or document before assessing");
  }
  const profile = profileSchema.safeParse(application.applicantProfile);
  if (!profile.success) {
    throw new HttpError(422, "invalid_input", "application has no valid applicantProfile");
  }
  if (!application.vehicleMake || !application.vehicleModel || !application.vehicleYear) {
    throw new HttpError(422, "invalid_input", "vehicle make, model and year are required");
  }
  const vehicle = { make: application.vehicleMake, model: application.vehicleModel, year: application.vehicleYear };

  await prisma.application.update({ where: { id: applicationId }, data: { status: "PROCESSING" } });
  const started = Date.now();
  const t = config.timeoutsMs;
  const notes: string[] = [];

  try {
    // 1. damage and documents run in parallel (contract section 0).
    const [damage, docs]: Outcome[] = await Promise.all([
      photos.length === 0
        ? Promise.resolve(skipped("no photos uploaded"))
        : callService("damage", {
            applicationId,
            images: photos.map((a) => ({ assetId: a.id, fileUrl: a.fileUrl })),
          }, t.default).then(fromCall),
      documents.length === 0
        ? Promise.resolve(skipped("no documents uploaded"))
        : callService("documents", {
            applicationId,
            documents: documents.map((a) => ({
              assetId: a.id,
              fileUrl: a.fileUrl,
              documentType: a.documentType ?? "UNKNOWN",
            })),
          }, t.default).then(fromCall),
    ]);

    // 2. valuation (needs the damage items). It is also called when damage failed or was
    //    skipped, with no damage items; the decision service then forces a human review.
    const picked = pickDamageItems(damage);
    if (picked.note) notes.push(picked.note);
    const valuation = fromCall(
      await callService("valuation", {
        applicationId,
        vehicle: { ...vehicle, mileageKm: application.vehicleMileageKm ?? null },
        damage: picked.items,
      }, t.default),
    );

    // 3. default risk (needs loanToValue = loanAmount / adjustedValue, computed here).
    const adjusted = num(valuation.data?.adjustedValue);
    const loanToValue = adjusted !== null && adjusted > 0 ? Math.round((application.loanAmount / adjusted) * 10000) / 10000 : null;
    let defaultRisk: Outcome;
    if (loanToValue !== null && loanToValue > 2) {
      // The service rejects loanToValue outside 0-2 (contract section 4). Sending null would hide
      // the model's strongest input, so the stage is skipped and a human reviews the case.
      defaultRisk = skipped(`loanToValue ${loanToValue} is above 2, the service's accepted range`);
      notes.push(defaultRisk.note as string);
    } else {
      const p = profile.data;
      defaultRisk = fromCall(
        await callService("defaultRisk", {
          applicationId,
          features: {
            loanToValue,
            applicantAge: p.age,
            employmentType: p.employmentType,
            creditScore: p.creditScore,
            activeLoanCount: p.activeLoanCount,
            delinquentAccountCount: p.delinquentAccountCount,
            creditHistoryMonths: p.creditHistoryMonths,
          },
        }, t.default),
      );
    }

    // 4. decision (needs everything that succeeded). A failed or skipped stage goes as null.
    const d = damage.data, x = docs.data, v = valuation.data, r = defaultRisk.data;
    const decision = fromCall(
      await callService("decision", {
        applicationId,
        application: { loanAmount: application.loanAmount, vehicle },
        stageStatus: {
          damage: damage.status,
          documents: docs.status,
          valuation: valuation.status,
          defaultRisk: defaultRisk.status,
        },
        damage: d ? { summary: d.summary ?? null, confidence: num(d.confidence), warnings: d.warnings ?? [] } : null,
        extraction: x
          ? {
              monthlyIncome: x.extracted?.monthlyIncome?.value ?? null,
              monthlyDebtPayments: x.extracted?.monthlyDebtPayments?.value ?? null,
              debtToIncomeRatio: x.debtToIncomeRatio ?? null,
              employmentStatus: x.extracted?.employmentStatus?.value ?? null,
              confidence: num(x.confidence),
              needsReview: x.needsReview ?? null,
              warnings: x.warnings ?? [],
            }
          : null,
        valuation: v
          ? {
              marketPrice: v.marketPrice ?? null,
              repairDeduction: v.repairDeduction ?? null,
              adjustedValue: v.adjustedValue ?? null,
              comparableCount: v.comparableCount ?? null,
              confidence: num(v.confidence),
              needsReview: v.needsReview ?? null,
              repairCostsIllustrative: Array.isArray(v.repairBreakdown)
                ? v.repairBreakdown.some((b: Obj) => b.isIllustrative === true)
                : null,
              warnings: v.warnings ?? [],
            }
          : null,
        defaultRisk: r
          ? {
              defaultProbability: r.defaultProbability ?? null,
              riskBand: r.riskBand ?? null,
              topFactors: r.topFactors ?? [],
              confidence: num(r.confidence),
              warnings: r.warnings ?? [],
            }
          : null,
      }, t.decision),
    );
    // A decision answer without a valid recommendation and score is treated as failed: never invent one.
    const dd = decision.data;
    const rec: Rec | null = dd ? (RECOMMENDATIONS.find((x2) => x2 === dd.recommendation) ?? null) : null;
    const score = dd ? num(dd.riskScore) : null;
    if (decision.status === "ok" && (rec === null || score === null)) {
      decision.status = "failed";
      decision.error = { code: "invalid_response", message: "decision answer has no valid recommendation or riskScore", httpStatus: null };
      decision.data = null;
    }

    // 5. human-review flag: contract 1.7 safety net, computed by the backend.
    //    EXTENSION: a skipped stage also forces review (the decision service does the same).
    const stages: Record<StageName, Outcome> = { damage, documents: docs, valuation, defaultRisk, decision };
    const reasons: string[] = [];
    if (decision.data?.needsHumanReview === true) reasons.push("decision_service_flagged_review");
    for (const [name, o] of Object.entries(stages) as [StageName, Outcome][]) {
      if (o.status === "failed") reasons.push(`stage_failed:${name}`);
      else if (o.status === "skipped") reasons.push(`stage_skipped:${name}`);
      else {
        const c = num(o.data?.confidence);
        if (c !== null && c < config.confidenceThreshold) reasons.push(`low_confidence:${name}:${c}`);
      }
    }
    if (decision.status === "ok" && rec === "REVIEW") reasons.push("recommendation_review");
    // Policy: every decision is checked by a human before it is final (contract 0.7). The real
    // signals above stay in the list, so a routine check can be told apart from an urgent one.
    if (config.humanFinalCheck) reasons.push("human_final_check_policy");
    const needsHumanReview = reasons.length > 0;

    const meta = {
      stageStatus: Object.fromEntries(Object.entries(stages).map(([k, o]) => [k, o.status])),
      stages: Object.fromEntries(
        Object.entries(stages).map(([k, o]) => [
          k,
          { status: o.status, ms: o.ms, attempts: o.attempts, requestId: o.requestId, error: o.error, note: o.note },
        ]),
      ),
      totalMs: Date.now() - started,
      reviewReasons: reasons,
      notes,
      damageItemsFromAssetId: picked.assetId, // the photo whose detections were priced (rule A)
      loanToValueComputed: loanToValue, // computed by the backend; NOT sent when above 2 (stage skipped)
      confidenceThreshold: config.confidenceThreshold,
      humanFinalCheck: config.humanFinalCheck,
      assessedAt: new Date().toISOString(),
    };

    const fields = {
      damageResult: toJson(damage.data),
      extractionResult: toJson(docs.data),
      valuationResult: toJson(valuation.data),
      defaultResult: toJson(defaultRisk.data),
      decisionResult: toJson(decision.data),
      defaultScore: num(defaultRisk.data?.defaultProbability),
      marketPrice: num(valuation.data?.marketPrice) === null ? null : Math.round(num(valuation.data?.marketPrice) as number),
      riskScore: decision.status === "ok" ? score : null,
      recommendation: decision.status === "ok" ? rec : null,
      confidence: decision.status === "ok" ? num(decision.data?.confidence) : null,
      needsHumanReview,
      pipelineMeta: toJson(meta),
    };

    const assessment = await prisma.assessment.upsert({
      where: { applicationId },
      create: { applicationId, ...fields },
      update: { ...fields, reviewerDecision: null, reviewerNote: null, reviewedAt: null },
    });

    const status = needsHumanReview ? "PENDING_REVIEW" : rec === "APPROVE" ? "APPROVED" : "REJECTED";
    await prisma.application.update({ where: { id: applicationId }, data: { status } });

    return { applicationId, status, assessment };
  } catch (err) {
    // Unexpected failure (for example the database): do not leave the application stuck in PROCESSING.
    await prisma.application.update({ where: { id: applicationId }, data: { status: "DRAFT" } }).catch(() => undefined);
    throw err;
  }
}