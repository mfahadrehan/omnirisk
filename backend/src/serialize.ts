import { prisma } from "./db";

// One query used by GET /:id, the review route and anything else that returns a full application.
export async function loadApplication(id: string) {
  return prisma.application.findUnique({
    where: { id },
    include: { assets: { orderBy: { createdAt: "asc" } }, assessment: true },
  });
}
export type LoadedApplication = NonNullable<Awaited<ReturnType<typeof loadApplication>>>;

export type ReviewAction = "CONFIRMED" | "OVERRIDDEN" | "DECIDED";

// CONFIRMED: the human decision equals the system's APPROVE/REJECT. OVERRIDDEN: it differs.
// DECIDED: the system had no APPROVE/REJECT (it said REVIEW, or the decision service failed).
export function reviewAction(recommendation: string | null, decision: string | null): ReviewAction | null {
  if (!decision) return null;
  if (recommendation === "APPROVE" || recommendation === "REJECT") {
    return recommendation === decision ? "CONFIRMED" : "OVERRIDDEN";
  }
  return "DECIDED";
}

export function serializeApplication(a: LoadedApplication) {
  const s = a.assessment;
  return {
    id: a.id,
    status: a.status,
    createdAt: a.createdAt,
    loanAmount: a.loanAmount,
    vehicle: { make: a.vehicleMake, model: a.vehicleModel, year: a.vehicleYear, mileageKm: a.vehicleMileageKm },
    applicantProfile: a.applicantProfile,
    assets: a.assets.map((x) => ({
      id: x.id,
      type: x.type,
      documentType: x.documentType,
      fileUrl: x.fileUrl,
      originalName: x.originalName,
      mimeType: x.mimeType,
      sizeBytes: x.sizeBytes,
    })),
    assessment: s
      ? {
          id: s.id,
          createdAt: s.createdAt,
          recommendation: s.recommendation,
          riskScore: s.riskScore,
          confidence: s.confidence,
          needsHumanReview: s.needsHumanReview,
          defaultScore: s.defaultScore,
          marketPrice: s.marketPrice,
          damageResult: s.damageResult,
          extractionResult: s.extractionResult,
          valuationResult: s.valuationResult,
          defaultResult: s.defaultResult,
          decisionResult: s.decisionResult,
          pipelineMeta: s.pipelineMeta,
          review: {
            decision: s.reviewerDecision,
            note: s.reviewerNote,
            reviewedAt: s.reviewedAt,
            action: reviewAction(s.recommendation, s.reviewerDecision),
          },
        }
      : null,
  };
}
