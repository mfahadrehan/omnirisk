"""The damage service's logic without any web code: photo bytes in, contract-shaped dicts out.
Used by api.py (FastAPI) and predict_cli.py (command line). Easy to test with a fake detector.

Contract: docs/api-contract.md section 2.
"""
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


def image_confidence(kept_scores: list[float], best_below: float | None, quality_flags: list[str]) -> float:
    """Contract rule (draft): mean detection score; with no detections, 1 minus the highest below-threshold
    candidate score; capped when the photo has quality flags. A heuristic, NOT a calibrated probability.
    Caution: the model finds only about 61% of labelled damage (test recall), so a high confidence for
    'no damage found' is weak evidence."""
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
        kept = sorted((d for d in raw if d.score >= self.score_threshold), key=lambda d: -d.score)
        below = [d.score for d in raw if d.score < self.score_threshold]
        detections = []
        for d in kept:
            x1, y1, x2, y2 = (min(max(v, 0.0), 1.0) for v in d.box)
            w, h = x2 - x1, y2 - y1
            detections.append({
                "label": d.label,
                "part": None,  # CarDD has no part labels; always null in damage-1.0
                "severity": severity_from_area(w * h, self.severity_thresholds),
                "areaRatio": round(w * h, 4),
                "bbox": [round(x1, 4), round(y1, 4), round(w, 4), round(h, 4)],  # [x, y, width, height]
                "score": round(d.score, 4),
            })
        conf = image_confidence([d.score for d in kept], max(below) if below else None, flags)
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
