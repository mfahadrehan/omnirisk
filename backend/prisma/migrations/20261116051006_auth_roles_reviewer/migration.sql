/*
  Warnings:

  - A unique constraint covering the columns `[underwriterCode]` on the table `User` will be added. If there are existing duplicate values, this will fail.

*/
-- AlterTable
ALTER TABLE "Assessment" ADD COLUMN     "reviewedById" TEXT;

-- AlterTable
ALTER TABLE "User" ADD COLUMN     "name" TEXT NOT NULL DEFAULT 'Unnamed',
ADD COLUMN     "underwriterCode" TEXT;

-- CreateIndex
CREATE INDEX "Assessment_reviewedById_idx" ON "Assessment"("reviewedById");

-- CreateIndex
CREATE UNIQUE INDEX "User_underwriterCode_key" ON "User"("underwriterCode");

-- AddForeignKey
ALTER TABLE "Assessment" ADD CONSTRAINT "Assessment_reviewedById_fkey" FOREIGN KEY ("reviewedById") REFERENCES "User"("id") ON DELETE SET NULL ON UPDATE CASCADE;
