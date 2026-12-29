import { Router } from "express";
import { z } from "zod";
import bcrypt from "bcryptjs";
import { Prisma } from "@prisma/client";
import { prisma } from "../db";
import { config } from "../config";
import { HttpError } from "../http";
import { requireAuth, requireRole } from "../auth";
import { reviewAction } from "../serialize";

export const adminRouter = Router();
adminRouter.use(requireAuth);

function zodMessage(err: z.ZodError): string {
  return err.issues.map((i) => `${i.path.join(".") || "body"}: ${i.message}`).join("; ");
}

// GET /api/admin/stats : ADMIN and UNDERWRITER. Every number comes from the database, nothing is estimated.
adminRouter.get("/stats", requireRole("ADMIN", "UNDERWRITER"), async (_req, res) => {
  const since = new Date();
  since.setUTCDate(since.getUTCDate() - 13);
  since.setUTCHours(0, 0, 0, 0);

  const [byStatus, recent, assessments, pending] = await Promise.all([
    prisma.application.groupBy({ by: ["status"], _count: { _all: true } }),
    prisma.application.findMany({ where: { createdAt: { gte: since } }, select: { createdAt: true } }),
    prisma.assessment.findMany({ select: { recommendation: true, reviewerDecision: true } }),
    prisma.assessment.findMany({ where: { application: { status: "PENDING_REVIEW" } }, select: { pipelineMeta: true } }),
  ]);

  const status: Record<string, number> = { DRAFT: 0, PROCESSING: 0, PENDING_REVIEW: 0, APPROVED: 0, REJECTED: 0 };
  for (const row of byStatus) status[row.status] = row._count._all;
  const total = Object.values(status).reduce((a, b) => a + b, 0);

  // "Urgent" = a pending case with any review reason other than the routine human-final-check policy
  // (same rule as the queue list).
  let urgentPending = 0;
  for (const p of pending) {
    const meta = p.pipelineMeta as unknown as { reviewReasons?: unknown } | null;
    const reasons = Array.isArray(meta?.reviewReasons) ? (meta.reviewReasons as string[]) : [];
    if (reasons.some((r) => r !== "human_final_check_policy")) urgentPending++;
  }

  const byRecommendation = { APPROVE: 0, REVIEW: 0, REJECT: 0, none: 0 };
  const reviews = { CONFIRMED: 0, OVERRIDDEN: 0, DECIDED: 0 };
  for (const a of assessments) {
    byRecommendation[a.recommendation ?? "none"]++;
    const action = reviewAction(a.recommendation, a.reviewerDecision);
    if (action) reviews[action]++;
  }

  // Applications created per day, last 14 days (UTC dates).
  const perDay: { date: string; count: number }[] = [];
  for (let i = 0; i < 14; i++) {
    const d = new Date(since);
    d.setUTCDate(since.getUTCDate() + i);
    perDay.push({ date: d.toISOString().slice(0, 10), count: 0 });
  }
  for (const r of recent) {
    const day = perDay.find((x) => x.date === r.createdAt.toISOString().slice(0, 10));
    if (day) day.count++;
  }

  res.json({
    generatedAt: new Date().toISOString(),
    counts: {
      total,
      draft: status.DRAFT,
      processing: status.PROCESSING,
      pendingReview: status.PENDING_REVIEW,
      approved: status.APPROVED,
      rejected: status.REJECTED,
      urgentPending,
    },
    byRecommendation,
    reviews: { confirmed: reviews.CONFIRMED, overridden: reviews.OVERRIDDEN, decided: reviews.DECIDED },
    perDay,
  });
});

// GET /api/admin/users : ADMIN only, read-only. Never returns password hashes.
adminRouter.get("/users", requireRole("ADMIN"), async (_req, res) => {
  const users = await prisma.user.findMany({
    orderBy: { createdAt: "desc" },
    select: {
      id: true,
      email: true,
      name: true,
      role: true,
      underwriterCode: true,
      createdAt: true,
      _count: { select: { applications: true, reviews: true } },
    },
  });
  res.json({
    users: users.map(({ _count, ...u }) => ({ ...u, applicationCount: _count.applications, reviewCount: _count.reviews })),
  });
});

// bcrypt only uses the first 72 bytes of a password, so longer ones are rejected instead of cut.
const createUnderwriterSchema = z.object({
  name: z.string().trim().min(1, "is required").max(80),
  email: z.string().trim().max(254).toLowerCase().pipe(z.email("must be a valid email address")),
  password: z
    .string()
    .min(10, "must be at least 10 characters")
    .refine((p) => Buffer.byteLength(p, "utf8") <= 72, "must be at most 72 bytes"),
});

// Next code in the sequence UW-0001, UW-0002, ... Codes are unique in the database; a rare clash
// between two simultaneous creations is retried below.
async function nextUnderwriterCode(tx: Prisma.TransactionClient): Promise<string> {
  const last = await tx.user.findFirst({
    where: { underwriterCode: { not: null } },
    orderBy: { underwriterCode: "desc" },
    select: { underwriterCode: true },
  });
  const n = last?.underwriterCode ? parseInt(last.underwriterCode.slice(3), 10) + 1 : 1;
  return `UW-${String(n).padStart(4, "0")}`;
}

// POST /api/admin/underwriters : ADMIN only. Underwriters cannot sign themselves up.
adminRouter.post("/underwriters", requireRole("ADMIN"), async (req, res) => {
  const parsed = createUnderwriterSchema.safeParse(req.body);
  if (!parsed.success) throw new HttpError(422, "invalid_input", zodMessage(parsed.error));
  const { name, email, password } = parsed.data;

  if (await prisma.user.findUnique({ where: { email } })) {
    throw new HttpError(409, "email_taken", "an account with this email already exists");
  }
  const passwordHash = await bcrypt.hash(password, config.auth.bcryptRounds);

  for (let attempt = 0; attempt < 3; attempt++) {
    try {
      const user = await prisma.$transaction(async (tx) => {
        const underwriterCode = await nextUnderwriterCode(tx);
        return tx.user.create({
          data: { name, email, passwordHash, role: "UNDERWRITER", underwriterCode },
          select: { id: true, email: true, name: true, role: true, underwriterCode: true, createdAt: true },
        });
      });
      res.status(201).json({ user });
      return;
    } catch (err) {
      const clash = err instanceof Prisma.PrismaClientKnownRequestError && err.code === "P2002";
      if (!clash) throw err;
    }
  }
  throw new HttpError(409, "conflict", "could not create the account (email or code clash), try again");
});
