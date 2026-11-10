"""Reasoner interface. One method: explain(request, score) -> ReasonerOutput.

REASONER=stub|gemini in ml-services/.env selects the implementation (default stub).
A reasoner explains the score computed by scoring.py; it never sets the score.
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any

from . import env
from .schemas import ReasonerOutput
from .scoring import ScoreResult


class ReasonerError(Exception):
    """The reasoner could not produce valid output. The API maps this to 502 upstream_error."""


class ReasonerConfigError(Exception):
    """Bad configuration (unknown REASONER, missing Gemini key or model). Fail at startup."""


class Reasoner(ABC):
    name: str = "base"          # goes into the response field `reasoner`
    llm_model: str | None = None  # goes into the response field `llmModel` (None for the stub)

    @abstractmethod
    def explain(self, req: dict[str, Any], score: ScoreResult) -> ReasonerOutput:
        """Return reasons (2-6), a narrative (<=120 words) and the review flag."""


def get_reasoner() -> Reasoner:
    kind = (env.get("REASONER", "stub") or "stub").strip().lower()
    if kind == "stub":
        from .stub_reasoner import StubReasoner
        return StubReasoner()
    if kind == "gemini":
        from .gemini_reasoner import GeminiReasoner
        return GeminiReasoner()
    raise ReasonerConfigError(f"REASONER must be 'stub' or 'gemini', got {kind!r}")
