import { Router } from "express";
import { z } from "zod";
import bcrypt from "bcryptjs";
import rateLimit from "express-rate-limit";
import { prisma } from "../db";
import { config } from "../config";
import { HttpError } from "../http";
import { requireAuth, signToken, toAuthUser } from "../auth";

export const authRouter = Router();

function zodMessage(err: z.ZodError): string {
  return err.issues.map((i) => `${i.path.join(".") || "body"}: ${i.message}`).join("; ");
}

// bcrypt only uses the first 72 bytes of a password, so longer ones are rejected instead of cut.
const passwordSchema = z
  .string()
  .min(10, "must be at least 10 characters")
  .refine((p) => Buffer.byteLength(p, "utf8") <= 72, "must be at most 72 bytes");

const emailSchema = z.string().trim().max(254).toLowerCase().pipe(z.email("must be a valid email address"));

const signupSchema = z.object({
  name: z.string().trim().min(1, "is required").max(80),
  email: emailSchema,
  password: passwordSchema,
});

const loginSchema = z.object({
  email: z.string().trim().toLowerCase().max(254),
  password: z.string().min(1, "is required").max(200),
});

// Limits password guessing per IP (prototype level; counters live in memory and reset on restart).
const loginLimiter = rateLimit({
  windowMs: config.auth.loginWindowMs,
  limit: config.auth.loginMaxAttempts,
  standardHeaders: "draft-7",
  legacyHeaders: false,
  handler: (_req, res) => {
    res.status(429).json({
      error: { code: "too_many_attempts", message: "too many login attempts, wait a few minutes and try again" },
    });
  },
});

// Compared against when the email is unknown, so both failures take about the same time.
const DUMMY_HASH = bcrypt.hashSync("not-a-real-password", config.auth.bcryptRounds);

// POST /api/auth/signup : public. The role is ALWAYS APPLICANT; any "role" field in the body is ignored.
authRouter.post("/signup", async (req, res) => {
  const parsed = signupSchema.safeParse(req.body);
  if (!parsed.success) throw new HttpError(422, "invalid_input", zodMessage(parsed.error));
  const { name, email, password } = parsed.data;

  const passwordHash = await bcrypt.hash(password, config.auth.bcryptRounds);
  try {
    const user = await prisma.user.create({ data: { name, email, passwordHash, role: "APPLICANT" } });
    res.status(201).json({ token: signToken(user), user: toAuthUser(user) });
  } catch (err) {
    if ((err as { code?: string })?.code === "P2002") {
      throw new HttpError(409, "email_taken", "an account with this email already exists");
    }
    throw err;
  }
});

// POST /api/auth/login
authRouter.post("/login", loginLimiter, async (req, res) => {
  const parsed = loginSchema.safeParse(req.body);
  if (!parsed.success) throw new HttpError(422, "invalid_input", zodMessage(parsed.error));
  const { email, password } = parsed.data;

  const user = await prisma.user.findUnique({ where: { email } });
  const ok = await bcrypt.compare(password, user?.passwordHash ?? DUMMY_HASH);
  if (!user || !ok) throw new HttpError(401, "invalid_credentials", "invalid email or password");
  res.json({ token: signToken(user), user: toAuthUser(user) });
});

// GET /api/auth/me : who the token belongs to (also how the frontend checks that a stored token is still valid).
authRouter.get("/me", requireAuth, (req, res) => {
  res.json({ user: req.user });
});
