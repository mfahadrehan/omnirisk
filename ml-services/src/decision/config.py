"""Decision service settings (OmniRisk, port 8004).

EVERYTHING IN THIS FILE IS A DESIGN CHOICE, NOT A MEASURED VALUE.
No data exists to calibrate the score or the APPROVE / REVIEW / REJECT cutoffs.
The default-risk model is weak (test ROC-AUC 0.6222), so the rules below are
deliberately conservative: APPROVE and REJECT are hard to reach, REVIEW is the
default when evidence is thin. If you change a value, say so in the report.
"""
import os

# ---------------------------------------------------------------------------
# 1. Anchor: defaultProbability -> base score (0-100)
# ---------------------------------------------------------------------------
# base = defaultProbability / PROB_AT_SCORE_100 * 100, clamped to 0-100.
# Design choice: a probability of 0.50 maps to 100. For orientation only: the
# training default rate was 0.2171 and the LOW/HIGH risk bands of
# default-rf-1.0.0 start at 0.1587 and 0.2707 (contract section 4).
PROB_AT_SCORE_100 = 0.50

# Used ONLY when the default-risk stage is unavailable. It is the training
# default rate (21.71%, contract section 4 / status file), i.e. "no information
# about this applicant". It always comes with the warning
# `default_risk_unavailable` and can never produce APPROVE.
FALLBACK_DEFAULT_PROBABILITY = 0.2171

# ---------------------------------------------------------------------------
# 2. Rule-based adjustments (points added to the base score)
# ---------------------------------------------------------------------------
# 2a. Damage severity (damage.summary.overallSeverity). Severity is a heuristic
# derived from box area, and the detector's recall is 0.608, so "none" is weak
# evidence of no damage; the points stay small for that reason.
DAMAGE_SEVERITY_POINTS = {"none": 0, "minor": 3, "moderate": 8, "severe": 15}
# +1 point for every damage item after the first, capped.
EXTRA_DAMAGE_POINTS_EACH = 1
EXTRA_DAMAGE_POINTS_CAP = 4

# 2b. loanToAdjustedValue = loanAmount / valuation.adjustedValue.
# CAUTION (double counting): the default model already uses loanToValue as its
# strongest feature (31.6% of SHAP importance), so these points partly repeat
# what the base score already contains. They are kept small on purpose and are
# useful mainly because the default model was trained on another market.
# Each pair is (exclusive upper bound, points); the last bound is infinity.
LTAV_BANDS = [
    (0.60, -3),
    (0.80, 0),
    (1.00, 5),
    (1.20, 10),
    (float("inf"), 15),
]

# 2c. Missing or low-confidence inputs. These are NOT evidence of risk; they
# mean "we know less". They add a few points and also block APPROVE (section 3).
# Points when a stage failed, was skipped, or is missing (for valuation: also
# when the market price is null).
MISSING_STAGE_POINTS = {"damage": 5, "documents": 3, "valuation": 8, "defaultRisk": 0}
# defaultRisk is 0 here because its absence is handled by the fallback
# probability above plus a forced REVIEW.
LOW_CONFIDENCE_POINTS_PER_STAGE = 2
# All uncertainty points together are capped so they cannot dominate the score.
UNCERTAINTY_POINTS_CAP = 12

# Same variable name and default as the backend (contract section 1.7).
CONFIDENCE_THRESHOLD = float(os.getenv("CONFIDENCE_THRESHOLD", "0.6"))

# ---------------------------------------------------------------------------
# 3. Recommendation from the score
# ---------------------------------------------------------------------------
# APPROVE needs score <= APPROVE_MAX_SCORE AND no review gate (see scoring.py:
# failed/skipped stage, null price, a needsReview flag, any used stage below
# CONFIDENCE_THRESHOLD, default-risk unavailable, or a default-model input outside
# its training range (warning feature_out_of_range_*)).
APPROVE_MAX_SCORE = 35
# REJECT needs score >= REJECT_MIN_SCORE AND no review gate. Automatic rejection
# on a model with ROC-AUC 0.62 is risky (the HIGH band still had about 69%
# non-defaulters in the test split), so REJECT requires corroborated, clean
# inputs. Everything else is REVIEW.
REJECT_MIN_SCORE = 70

# ---------------------------------------------------------------------------
# 4. Service confidence
# ---------------------------------------------------------------------------
# confidence = min(confidence of the stages actually used)
#              - CONFIDENCE_PENALTY_PER_MISSING_STAGE for each failed, skipped
#              or missing stage, floored at 0.0 (contract section 6 rule).
CONFIDENCE_PENALTY_PER_MISSING_STAGE = 0.10
