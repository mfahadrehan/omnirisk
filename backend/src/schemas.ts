import { z } from "zod";

// Fields the default-risk model needs (contract section 4). Null means "unknown" and the
// service imputes it with a confidence penalty. employmentType is required (open question 9).
// The numeric ranges below are input sanity checks (design constants), not model facts.
export const profileSchema = z.object({
  age: z.number().int().min(18).max(100),
  employmentType: z.enum(["SALARIED", "SELF_EMPLOYED", "OTHER"]),
  creditScore: z.number().int().min(0).max(900).nullable(), // null or 0 = no bureau history
  activeLoanCount: z.number().int().min(0).max(100).nullable(),
  delinquentAccountCount: z.number().int().min(0).max(100).nullable(),
  creditHistoryMonths: z.number().int().min(0).max(1200).nullable(),
});

export type ApplicantProfile = z.infer<typeof profileSchema>;
