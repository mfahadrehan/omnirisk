-- AlterTable
ALTER TABLE "Application" ADD COLUMN     "applicantProfile" JSONB;

-- AlterTable
ALTER TABLE "Assessment" ADD COLUMN     "decisionResult" JSONB,
ADD COLUMN     "defaultResult" JSONB,
ADD COLUMN     "valuationResult" JSONB;

-- CreateTable
CREATE TABLE "RepairCost" (
    "id" TEXT NOT NULL,
    "label" TEXT NOT NULL,
    "severity" TEXT NOT NULL,
    "costPkr" INTEGER,
    "source" TEXT,
    "isIllustrative" BOOLEAN NOT NULL DEFAULT true,
    "updatedAt" TIMESTAMP(3) NOT NULL DEFAULT CURRENT_TIMESTAMP,

    CONSTRAINT "RepairCost_pkey" PRIMARY KEY ("id")
);

-- CreateIndex
CREATE UNIQUE INDEX "RepairCost_label_severity_key" ON "RepairCost"("label", "severity");
