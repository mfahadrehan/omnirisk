import { PrismaClient } from "@prisma/client";

export const prisma = new PrismaClient();

// Login is cut for the demo, so every application belongs to one fixed demo user.
// The password hash is a placeholder: this account cannot log in anywhere.
export async function getDemoUser() {
  return prisma.user.upsert({
    where: { email: "demo@omnirisk.local" },
    update: {},
    create: { email: "demo@omnirisk.local", passwordHash: "login-disabled" },
  });
}
