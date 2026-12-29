/*
 * Creates (or updates) the ADMIN account from backend/.env:
 *   ADMIN_EMAIL, ADMIN_NAME, ADMIN_PASSWORD   (no default password exists anywhere in the repo)
 *
 *   cd backend
 *   npm run seed:admin
 *
 * Safe to re-run: it updates the same account and resets its password to the value in .env.
 */
import bcrypt from "bcryptjs";
import { z } from "zod";
import { config } from "../src/config"; // loads .env
import { prisma } from "../src/db";

async function main() {
  const parsed = z
    .object({
      email: z.string().trim().toLowerCase().pipe(z.email()),
      name: z.string().trim().min(1).max(80),
      password: z.string().min(10).refine((p) => Buffer.byteLength(p, "utf8") <= 72),
    })
    .safeParse({
      email: process.env.ADMIN_EMAIL,
      name: process.env.ADMIN_NAME,
      password: process.env.ADMIN_PASSWORD,
    });
  if (!parsed.success) {
    console.error("ADMIN_EMAIL, ADMIN_NAME and ADMIN_PASSWORD must be set in backend/.env (password 10 to 72 bytes).");
    process.exit(1);
  }
  const { email, name, password } = parsed.data;
  const passwordHash = await bcrypt.hash(password, config.auth.bcryptRounds);
  const user = await prisma.user.upsert({
    where: { email },
    update: { name, role: "ADMIN", passwordHash },
    create: { email, name, role: "ADMIN", passwordHash },
  });
  console.log(`Admin account ready: ${user.email} (role ${user.role}).`);
}

main()
  .catch((e) => {
    console.error(e);
    process.exit(1);
  })
  .finally(() => prisma.$disconnect());
