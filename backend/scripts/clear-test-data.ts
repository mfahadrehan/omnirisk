/*
 * Removes ALL applications (and, by cascade, their assets and assessments) plus the uploaded
 * files on disk. Keeps the demo user and the RepairCost table. For clearing test data only.
 *
 *   cd backend
 *   npx ts-node --transpile-only scripts/clear-test-data.ts          # dry run: counts only
 *   npx ts-node --transpile-only scripts/clear-test-data.ts --yes    # really delete
 */
import fs from "node:fs";
import path from "node:path";
import { PrismaClient } from "@prisma/client";
import { config } from "../src/config";

const prisma = new PrismaClient();

async function main() {
  const [apps, assets, assessments] = await Promise.all([
    prisma.application.count(),
    prisma.asset.count(),
    prisma.assessment.count(),
  ]);
  console.log(`Found: ${apps} application(s), ${assets} asset(s), ${assessments} assessment(s).`);
  console.log(`Upload folder: ${config.uploadDir}`);

  if (!process.argv.includes("--yes")) {
    console.log("\nDry run: nothing was deleted. Add --yes to delete.");
    return;
  }

  const stored = (await prisma.asset.findMany({ select: { storedName: true } }))
    .map((a) => a.storedName)
    .filter((n): n is string => !!n);

  const removed = await prisma.application.deleteMany({});
  console.log(`\nDeleted ${removed.count} application(s); assets and assessments went with them (cascade).`);

  let files = 0;
  for (const name of stored) {
    // Only plain file names inside the upload folder are touched.
    if (name !== path.basename(name)) continue;
    try {
      fs.unlinkSync(path.join(config.uploadDir, name));
      files++;
    } catch {
      /* already gone */
    }
  }
  console.log(`Removed ${files} uploaded file(s) from disk.`);

  const [a2, s2, m2] = await Promise.all([prisma.application.count(), prisma.asset.count(), prisma.assessment.count()]);
  console.log(`Now: ${a2} application(s), ${s2} asset(s), ${m2} assessment(s).`);
}

main()
  .catch((e) => {
    console.error("failed:", e);
    process.exit(1);
  })
  .finally(() => prisma.$disconnect());
