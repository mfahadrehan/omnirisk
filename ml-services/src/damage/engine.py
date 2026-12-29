"""The damage service's logic without any web code: photo bytes in, contract-shaped dicts out.
Used by api.py (FastAPI) and predict_cli.py (command line). Easy to test with a fake detector.

Contract: docs/api-contract.md section 2.
"""
import os
from typing import Literal

from PIL import Image
from pydantic import BaseModel, Field

from . import quality
from .detector import FLOOR
from .images import decode_and_prepare
from .severity import overall_severity, severity_from_area

SERVICE = "damage"
SCORE_THRESHOLD = 0.35  # confidence cut-off chosen on the VALIDATION split (best overall F1), see docs/results
QUALITY_CAP = 0.55      # image confidence is capped at this when a quality flag is set. Design constant, NOT measured.
                        # It is below the backend's CONFIDENCE_THRESHOLD (0.6), so a flagged photo triggers human review.
FLAG_WARNINGS = {"blurry": "blurry_image", "low_light": "low_light_image",
                 "reflection": "reflective_image", "low_resolution": "low_resolution_image"}
FALLBACK_CONF_CUTOFF = float(os.getenv("GEMINI_FALLBACK_CUTOFF", "0.40"))


class _GeminiDamageItem(BaseModel):
    label: Literal["dent", "scratch", "crack", "glass_shatter", "lamp_broken", "tire_flat"]
    part: str = Field(description="Car part name, e.g., front_bumper, back_bumper, hood, front_left_door, front_light")
    severity: Literal["minor", "moderate", "severe"]
    score: float = Field(ge=0.0, le=1.0)


class _GeminiAuditResponse(BaseModel):
    detections: list[_GeminiDamageItem]


def _overlap_over_damage(dmg_box: tuple[float, float, float, float], part_box: tuple[float, float, float, float]) -> float:
    x1 = max(dmg_box[0], part_box[0])
    y1 = max(dmg_box[1], part_box[1])
    x2 = min(dmg_box[2], part_box[2])
    y2 = min(dmg_box[3], part_box[3])
    inter = max(0.0, x2 - x1) * max(0.0, y2 - y1)
    dmg_area = max(1e-9, (dmg_box[2] - dmg_box[0]) * (dmg_box[3] - dmg_box[1]))
    return inter / dmg_area


def _match_part(dmg_box: tuple[float, float, float, float], parts: list) -> str | None:
    best_part = None
    best_overlap = 0.15  # minimum 15% of damage box must sit inside the body part
    for p in parts:
        if p.label == "object":
            continue
        ov = _overlap_over_damage(dmg_box, p.box)
        if ov > best_overlap:
            best_overlap = ov
            best_part = p.label
    return best_part


def _gemini_fallback(img: Image.Image) -> list[dict]:
    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        return []
    try:
        from google import genai
        from google.genai import types

        client = genai.Client(api_key=api_key)
        prompt = (
            "You are an automotive insurance inspector for OmniRisk. Inspect this vehicle photo carefully, "
            "paying special attention to front_bumper, back_bumper, grilles, headlights, fenders, and doors. "
            "Identify all visible exterior damages (dent, scratch, crack, glass_shatter, lamp_broken, tire_flat). "
            "If the car has zero visible damage, return an empty list."
        )
        resp = client.models.generate_content(
            model="gemini-2.5-flash",
            contents=[img, prompt],
            config=types.GenerateContentConfig(
                response_mime_type="application/json",
                response_schema=_GeminiAuditResponse,
                temperature=0.1,
            ),
        )
        parsed = _GeminiAuditResponse.model_validate_json(resp.text)
        return [
            {
                "label": item.label,
                "part": item.part,
                "severity": item.severity,
                "areaRatio": 0.0,
                "bbox": [0.0, 0.0, 0.0, 0.0],
                "score": round(item.score, 4),
            }
            for item in parsed.detections
        ]
    except Exception:  # noqa: BLE001
        return []


def image_confidence(kept_scores: list[float], best_below: float | None, quality_flags: list[str]) -> float:
    """Contract rule (draft): mean detection score; with no detections, 1 minus the highest below-threshold
    candidate score; capped when the photo has quality flags. A heuristic, NOT a calibrated probability."""
    if kept_scores:
        conf = sum(kept_scores) / len(kept_scores)
    else:
        conf = 1.0 - max(best_below or 0.0, FLOOR)
    return min(conf, QUALITY_CAP) if quality_flags else conf


class DamageEngine:
    def __init__(self, detector, severity_thresholds, quality_thresholds=None, score_threshold: float = SCORE_THRESHOLD):
        self.detector = detector
        self.severity_thresholds = severity_thresholds
        self.quality_thresholds = quality_thresholds
        self.score_threshold = score_threshold

    def analyse(self, asset_id: str, data: bytes) -> dict:
        """One photo -> one entry of the response's `images` list. Raises images.FileUnreachable if undecodable."""
        img, original_size = decode_and_prepare(data)
        flags = quality.flags(quality.image_metrics(img, original_size), self.quality_thresholds)
        raw = self.detector.detect(img)
        parts = getattr(self.detector, "detect_parts", lambda _: [])(img)

        kept = sorted((d for d in raw if d.score >= self.score_threshold), key=lambda d: -d.score)
        below = [d.score for d in raw if d.score < self.score_threshold]
        detections = []
        for d in kept:
            x1, y1, x2, y2 = (min(max(v, 0.0), 1.0) for v in d.box)
            w, h = x2 - x1, y2 - y1
            detections.append({
                "label": d.label,
                "part": _match_part((x1, y1, x2, y2), parts),
                "severity": severity_from_area(w * h, self.severity_thresholds),
                "areaRatio": round(w * h, 4),
                "bbox": [round(x1, 4), round(y1, 4), round(w, 4), round(h, 4)],  # [x, y, width, height]
                "score": round(d.score, 4),
            })

        max_score = max((d["score"] for d in detections), default=0.0)
        if not detections or max_score < FALLBACK_CONF_CUTOFF:
            fallback_dets = _gemini_fallback(img)
            if fallback_dets:
                detections = fallback_dets

        conf = image_confidence([d["score"] for d in detections], max(below) if below else None, flags)
        return {"assetId": asset_id, "qualityFlags": flags, "detections": detections, "confidence": round(conf, 4)}

    def respond(self, request_id: str, application_id: str, results: list[dict]) -> dict:
        warnings = []
        for r in results:
            warnings += [FLAG_WARNINGS[f] for f in r["qualityFlags"]]
        if self.quality_thresholds is None:
            warnings.append("quality_checks_not_calibrated")
        warnings = list(dict.fromkeys(warnings))  # de-duplicate, keep order
        all_det = [d for r in results for d in r["detections"]]
        return {
            "requestId": request_id,
            "applicationId": application_id,
            "service": SERVICE,
            "modelVersion": self.detector.model_version,
            "images": results,
            "summary": {
                "damageCount": len(all_det),
                "overallSeverity": overall_severity([d["severity"] for d in all_det]),
                "affectedParts": sorted({d["part"] for d in all_det if d["part"]}),
            },
            "confidence": round(min(r["confidence"] for r in results), 4),  # the weakest photo drives the case
            "warnings": warnings,
        }