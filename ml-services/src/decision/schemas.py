"""Pydantic models shared by both reasoners.

ReasonerOutput is exactly what a reasoner may return: reasons, a narrative and a
review flag. It cannot carry a score or a recommendation, so a reasoner (stub or
Gemini) has no way to change the deterministic result from scoring.py.
The same model produces the JSON schema sent to Gemini.
"""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field, field_validator

MAX_NARRATIVE_WORDS = 120  # contract section 6


class Reason(BaseModel):
    factor: str = Field(min_length=1, max_length=60, description="Name of the input this reason is about, e.g. loanToAdjustedValue.")
    impact: Literal["increases_risk", "decreases_risk", "neutral"]
    detail: str = Field(min_length=1, max_length=600, description="One to three plain sentences tied to a real input value.")


class ReasonerOutput(BaseModel):
    reasons: list[Reason] = Field(min_length=2, max_length=6)
    narrative: str = Field(min_length=1, description="Plain-language summary, at most 120 words.")
    needsHumanReview: bool

    @field_validator("narrative")
    @classmethod
    def _narrative_length(cls, v: str) -> str:
        n = len(v.split())
        if n > MAX_NARRATIVE_WORDS:
            raise ValueError(f"narrative has {n} words, limit is {MAX_NARRATIVE_WORDS}")
        return v
