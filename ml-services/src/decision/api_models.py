"""Request models for POST /v1/decision/assess (contract section 6, 0.5-draft).

Validation rules: required ids, loanAmount > 0, all four stageStatus values, and
range checks (probabilities and confidences 0-1, no negative money). Unknown
extra keys are ignored (contract: extra keys are allowed). A stage block may be
null; a status of "ok" with a null block is accepted and treated as a missing
stage by scoring.py (never invented).
"""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class _M(BaseModel):
    model_config = ConfigDict(extra="ignore")


Unit = Field(default=None, ge=0, le=1)  # 0-1 fraction or null
Money = Field(default=None, ge=0)  # PKR, null allowed


class Vehicle(_M):
    make: str | None = None
    model: str | None = None
    year: int | None = Field(default=None, ge=1900, le=2100)


class Application(_M):
    loanAmount: float = Field(gt=0)
    vehicle: Vehicle | None = None


class StageStatus(_M):
    damage: Literal["ok", "failed", "skipped"]
    documents: Literal["ok", "failed", "skipped"]
    valuation: Literal["ok", "failed", "skipped"]
    defaultRisk: Literal["ok", "failed", "skipped"]


class DamageSummary(_M):
    damageCount: int = Field(ge=0)
    overallSeverity: Literal["none", "minor", "moderate", "severe"]
    affectedParts: list[str] = []


class DamageBlock(_M):
    summary: DamageSummary
    confidence: float | None = Unit
    warnings: list[str] = []


class ExtractionBlock(_M):
    monthlyIncome: float | None = Money
    monthlyDebtPayments: float | None = Money
    debtToIncomeRatio: float | None = Money
    employmentStatus: Literal["SALARIED", "SELF_EMPLOYED", "OTHER"] | None = None
    confidence: float | None = Unit
    needsReview: bool | None = None
    warnings: list[str] = []


class ValuationBlock(_M):
    marketPrice: float | None = Money
    repairDeduction: float | None = Money
    adjustedValue: float | None = Money
    comparableCount: int | None = Field(default=None, ge=0)
    confidence: float | None = Unit
    needsReview: bool | None = None
    repairCostsIllustrative: bool | None = None
    warnings: list[str] = []


class TopFactor(_M):
    feature: str
    value: float | str | None = None
    contribution: float
    direction: Literal["increases_risk", "decreases_risk"]


class DefaultRiskBlock(_M):
    defaultProbability: float | None = Unit
    riskBand: Literal["LOW", "MEDIUM", "HIGH"] | None = None
    topFactors: list[TopFactor] = []
    confidence: float | None = Unit
    warnings: list[str] = []


class DecisionRequest(_M):
    requestId: str = Field(min_length=1)
    applicationId: str = Field(min_length=1)
    application: Application
    stageStatus: StageStatus
    damage: DamageBlock | None = None
    extraction: ExtractionBlock | None = None
    valuation: ValuationBlock | None = None
    defaultRisk: DefaultRiskBlock | None = None
