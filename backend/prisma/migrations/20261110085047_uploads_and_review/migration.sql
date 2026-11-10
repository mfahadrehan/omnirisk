-- CreateEnum
CREATE TYPE "DocumentType" AS ENUM ('BANK_STATEMENT', 'SALARY_SLIP', 'INCOME_LETTER', 'LOAN_APPLICATION', 'UNKNOWN');

-- AlterTable
ALTER TABLE "Application" ADD COLUMN     "vehicleMileageKm" INTEGER;

-- AlterTable
ALTER TABLE "Assessment" ADD COLUMN     "pipelineMeta" JSONB,
ADD COLUMN     "reviewedAt" TIMESTAMP(3),
ADD COLUMN     "reviewerDecision" "Recommendation",
ADD COLUMN     "reviewerNote" TEXT;

-- AlterTable
ALTER TABLE "Asset" ADD COLUMN     "documentType" "DocumentType",
ADD COLUMN     "mimeType" TEXT,
ADD COLUMN     "originalName" TEXT,
ADD COLUMN     "sizeBytes" INTEGER,
ADD COLUMN     "storedName" TEXT;

-- CreateIndex
CREATE INDEX "Application_status_idx" ON "Application"("status");

-- CreateIndex
CREATE INDEX "Assessment_needsHumanReview_idx" ON "Assessment"("needsHumanReview");
