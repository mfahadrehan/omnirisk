import { Router } from "express";
import { z } from "zod";
import { randomUUID } from "node:crypto";
import { writeFile, unlink } from "node:fs/promises";
import path from "node:path";
import { prisma } from "../db";
import { config } from "../config";
import { HttpError } from "../http";
import { profileSchema } from "../schemas";
import { runAssessment } from "../pipeline";
import { requireAuth, requireRole, type AuthUser } from "../auth";
import { loadApplication, reviewAction, serializeApplication } from "../serialize";
import { uploadMiddleware, detectFileType, MIME, EXT, type DetectedType } from "../uploads";

export const applicationsRouter = Router();

// Every route below needs a valid token. APPLICANT sees and changes only their own applications
// (someone else's id answers 404, so existence is not revealed). UNDERWRITER and ADMIN ("staff")
// see all applications and are the only roles that can make the human final decision.
applicationsRouter.use(requireAuth);

const isStaff = (u: AuthUser) => u.role === "ADMIN" || u.role === "UNDERWRITER";
const notFound = () => new HttpError(404, "not_found", "application not found");

const DOCUMENT_TYPES = [
  "BANK_STATEMENT",
  "SALARY_SLIP",
  "INCOME_LETTER",
  "LOAN_APPLICATION",
  "UNKNOWN",
] as const;
type DocumentTypeValue = (typeof DOCUMENT_TYPES)[number];

const createSchema = z.object({
  loanAmount: z.number().int().positive().max(1_000_000_000), // PKR, whole rupees
  vehicle: z.object({
    make: z.string().trim().min(1).max(40),
    model: z.string().trim().min(1).max(40),
    year: z
      .number()
      .int()
      .min(1980)
      .max(new Date().getFullYear() + 1),
    mileageKm: z.number().int().min(0).max(2_000_000).nullable().optional(),
  }),
  applicantProfile: profileSchema,
});

function zodMessage(err: z.ZodError): string {
  return err.issues.map((i) => `${i.path.join(".") || "body"}: ${i.message}`).join("; ");
}

// POST /api/applications : create a DRAFT application (JSON body).
applicationsRouter.post("/", requireRole("APPLICANT"), async (req, res) => {
  const parsed = createSchema.safeParse(req.body);
  if (!parsed.success) throw new HttpError(422, "invalid_input", zodMessage(parsed.error));
  const { loanAmount, vehicle, applicantProfile } = parsed.data;

  const user = req.user!;
  const created = await prisma.application.create({
    data: {
      applicantId: user.id,
      loanAmount,
      vehicleMake: vehicle.make,
      vehicleModel: vehicle.model,
      vehicleYear: vehicle.year,
      vehicleMileageKm: vehicle.mileageKm ?? null,
      applicantProfile,
    },
  });
  res.status(201).json({ id: created.id, status: created.status });
});

type Planned = {
  assetType: "CAR_IMAGE" | "DOCUMENT";
  documentType: DocumentTypeValue | null;
  file: Express.Multer.File;
  kind: DetectedType;
  storedName: string;
};

function cleanName(name: string): string {
  // Display only. It is never used to build a path.
  return name.replace(/[\u0000-\u001f]/g, "").slice(0, 200);
}

// POST /api/applications/:id/files : multipart upload.
// Fields: photos (JPEG/PNG, up to 10), documents (PDF/PNG/JPEG, up to 5),
// documentTypes (one value per document, same order; missing means UNKNOWN).
applicationsRouter.post("/:id/files", requireRole("APPLICANT"), uploadMiddleware, async (req, res) => {
  const application = await prisma.application.findUnique({
    where: { id: String(req.params.id) },
    include: { assets: true },
  });
  if (!application || application.applicantId !== req.user!.id) throw notFound();
  if (application.status !== "DRAFT") {
    throw new HttpError(
      409,
      "conflict",
      `files can only be added while the application is DRAFT (status is ${application.status})`,
    );
  }

  const files = (req.files ?? {}) as Record<string, Express.Multer.File[]>;
  const photos = files.photos ?? [];
  const documents = files.documents ?? [];
  if (photos.length + documents.length === 0) {
    throw new HttpError(422, "invalid_input", "no files received: use the fields 'photos' and 'documents'");
  }

  const problems: string[] = [];

  // documentTypes: one value, or one per document in the same order.
  const rawTypes: unknown = req.body?.documentTypes;
  const typeList: unknown[] = rawTypes === undefined ? [] : Array.isArray(rawTypes) ? rawTypes : [rawTypes];
  if (typeList.length > 0 && typeList.length !== documents.length) {
    problems.push(`documentTypes has ${typeList.length} value(s) for ${documents.length} document(s)`);
  }
  const docTypes: DocumentTypeValue[] = documents.map((_, i) => {
    const v = typeList[i];
    if (v === undefined) return "UNKNOWN";
    const ok = DOCUMENT_TYPES.find((t) => t === v);
    if (!ok) problems.push(`documentTypes[${i}] must be one of ${DOCUMENT_TYPES.join(", ")}`);
    return ok ?? "UNKNOWN";
  });

  const existingPhotos = application.assets.filter((a) => a.type === "CAR_IMAGE").length;
  const existingDocs = application.assets.filter((a) => a.type === "DOCUMENT").length;
  if (existingPhotos + photos.length > config.limits.maxPhotos) {
    problems.push(`at most ${config.limits.maxPhotos} photos per application (${existingPhotos} already stored)`);
  }
  if (existingDocs + documents.length > config.limits.maxDocuments) {
    problems.push(`at most ${config.limits.maxDocuments} documents per application (${existingDocs} already stored)`);
  }

  const planned: Planned[] = [];
  photos.forEach((file, i) => {
    const kind = detectFileType(file.buffer);
    if (kind !== "jpeg" && kind !== "png") {
      problems.push(`photos[${i}] "${cleanName(file.originalname)}": must be a JPEG or PNG image`);
      return;
    }
    planned.push({ assetType: "CAR_IMAGE", documentType: null, file, kind, storedName: `${randomUUID()}${EXT[kind]}` });
  });
  documents.forEach((file, i) => {
    const kind = detectFileType(file.buffer);
    if (kind === null) {
      problems.push(`documents[${i}] "${cleanName(file.originalname)}": must be a PDF, PNG or JPEG file`);
      return;
    }
    if (file.size > config.limits.maxDocumentBytes) {
      problems.push(`documents[${i}] "${cleanName(file.originalname)}": larger than ${config.limits.maxDocumentBytes / (1024 * 1024)} MB`);
      return;
    }
    planned.push({ assetType: "DOCUMENT", documentType: docTypes[i] ?? "UNKNOWN", file, kind, storedName: `${randomUUID()}${EXT[kind]}` });
  });

  // Nothing is written to disk unless every file passed.
  if (problems.length > 0) throw new HttpError(422, "invalid_input", problems.join("; "));

  const written: string[] = [];
  try {
    for (const p of planned) {
      const target = path.join(config.uploadDir, p.storedName);
      await writeFile(target, p.file.buffer);
      written.push(target);
    }
    const assets = await prisma.$transaction(
      planned.map((p) =>
        prisma.asset.create({
          data: {
            applicationId: application.id,
            type: p.assetType,
            documentType: p.documentType,
            fileUrl: `${config.publicBaseUrl}/uploads/${p.storedName}`,
            storedName: p.storedName,
            originalName: cleanName(p.file.originalname),
            mimeType: MIME[p.kind], // from the detected type, not the client's header
            sizeBytes: p.file.size,
          },
        }),
      ),
    );
    res.status(201).json({
      applicationId: application.id,
      assets: assets.map((a) => ({
        id: a.id,
        type: a.type,
        documentType: a.documentType,
        fileUrl: a.fileUrl,
        originalName: a.originalName,
        mimeType: a.mimeType,
        sizeBytes: a.sizeBytes,
      })),
    });
  } catch (err) {
    await Promise.all(written.map((f) => unlink(f).catch(() => undefined)));
    throw err;
  }
});

// POST /api/applications/:id/assess : run the whole pipeline and save the result.
applicationsRouter.post("/:id/assess", requireRole("APPLICANT"), async (req, res) => {
  const owned = await prisma.application.findUnique({ where: { id: String(req.params.id) }, select: { applicantId: true } });
  if (!owned || owned.applicantId !== req.user!.id) throw notFound();
  const result = await runAssessment(String(req.params.id));
  res.json(result);
});

const STATUSES = ["DRAFT", "PROCESSING", "PENDING_REVIEW", "APPROVED", "REJECTED"] as const;

// GET /api/applications : newest first, at most 100. ?status=PENDING_REVIEW is the reviewer queue.
applicationsRouter.get("/", async (req, res) => {
  const raw = typeof req.query.status === "string" ? req.query.status : undefined;
  const status = STATUSES.find((s) => s === raw);
  if (raw !== undefined && !status) {
    throw new HttpError(422, "invalid_input", `status must be one of ${STATUSES.join(", ")}`);
  }
  const staff = isStaff(req.user!);
  const rows = await prisma.application.findMany({
    where: { ...(status ? { status } : {}), ...(staff ? {} : { applicantId: req.user!.id }) },
    orderBy: { createdAt: "desc" },
    take: 100,
    select: {
      id: true,
      status: true,
      createdAt: true,
      loanAmount: true,
      applicant: { select: { id: true, name: true, email: true } },
      vehicleMake: true,
      vehicleModel: true,
      vehicleYear: true,
      assessment: {
        select: {
          recommendation: true,
          riskScore: true,
          confidence: true,
          needsHumanReview: true,
          reviewerDecision: true,
          reviewedAt: true,
          pipelineMeta: true,
        },
      },
    },
  });
  res.json({
    applications: rows.map((r) => {
      // Why the case is in the queue. "Urgent" = any reason other than the routine human-final-check policy.
      const meta = (r.assessment?.pipelineMeta ?? null) as unknown as { reviewReasons?: unknown } | null;
      const reviewReasons: string[] = Array.isArray(meta?.reviewReasons) ? (meta.reviewReasons as string[]) : [];
      return {
      id: r.id,
      status: r.status,
      createdAt: r.createdAt,
      loanAmount: r.loanAmount,
      applicant: r.applicant,
      vehicle: { make: r.vehicleMake, model: r.vehicleModel, year: r.vehicleYear },
      assessment: r.assessment
        ? {
            recommendation: r.assessment.recommendation,
            riskScore: r.assessment.riskScore,
            confidence: r.assessment.confidence,
            needsHumanReview: r.assessment.needsHumanReview,
            reviewerDecision: r.assessment.reviewerDecision,
            reviewedAt: r.assessment.reviewedAt,
            reviewReasons,
            urgent: reviewReasons.some((x) => x !== "human_final_check_policy"),
          }
        : null,
      };
    }),
  });
});

// GET /api/applications/:id : everything the result page needs (all stage results included).
applicationsRouter.get("/:id", async (req, res) => {
  const application = await loadApplication(String(req.params.id));
  const staff = isStaff(req.user!);
  if (!application || (!staff && application.applicantId !== req.user!.id)) throw notFound();
  res.json(serializeApplication(application, staff));
});

const MIN_NOTE_LENGTH = 10; // design constant: a required note must say something

const reviewSchema = z.object({
  decision: z.enum(["APPROVE", "REJECT"]),
  note: z.string().trim().max(1000).optional(),
});

// PATCH /api/applications/:id/review : the human decision on a case waiting in the queue.
// A note is optional when the human CONFIRMS the system's APPROVE/REJECT and required otherwise
// (override, or the system said REVIEW / had no decision).
applicationsRouter.patch("/:id/review", requireRole("UNDERWRITER", "ADMIN"), async (req, res) => {
  const parsed = reviewSchema.safeParse(req.body);
  if (!parsed.success) throw new HttpError(422, "invalid_input", zodMessage(parsed.error));
  const { decision, note } = parsed.data;

  const id = String(req.params.id);
  const application = await loadApplication(id);
  if (!application) throw new HttpError(404, "not_found", "application not found");
  if (!application.assessment) {
    throw new HttpError(409, "conflict", "no assessment yet: run /assess first");
  }
  if (application.status !== "PENDING_REVIEW" || application.assessment.reviewedAt) {
    throw new HttpError(409, "conflict", `only cases waiting for review can be reviewed (status is ${application.status})`);
  }
  const action = reviewAction(application.assessment.recommendation, decision);
  if (action !== "CONFIRMED" && (note?.length ?? 0) < MIN_NOTE_LENGTH) {
    throw new HttpError(422, "invalid_input", `a note of at least ${MIN_NOTE_LENGTH} characters is required when overriding the system or deciding a REVIEW case`);
  }

  await prisma.$transaction([
    prisma.assessment.update({
      where: { applicationId: id },
      data: { reviewerDecision: decision, reviewerNote: note ? note : null, reviewedAt: new Date(), reviewedById: req.user!.id },
    }),
    prisma.application.update({
      where: { id },
      data: { status: decision === "APPROVE" ? "APPROVED" : "REJECTED" },
    }),
  ]);
  const fresh = await loadApplication(id);
  if (!fresh) throw new HttpError(500, "internal_error", "application disappeared after review");
  res.json(serializeApplication(fresh, true));
});
