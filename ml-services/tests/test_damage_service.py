"""Tests for the damage service. A FAKE detector stands in for the YOLO model, so these tests check the service's
own logic (contract shape, severity, confidence rule, quality flags, errors), not detection quality.
Detection quality is measured separately (docs/results)."""
import functools
import http.server
import io
import threading

import numpy as np
import pytest
from fastapi.testclient import TestClient
from PIL import Image

from src.damage import api, images, quality
from src.damage.detector import RawDetection
from src.damage.engine import QUALITY_CAP, DamageEngine, image_confidence

SEVERITY = (0.05, 0.20)  # explicit thresholds so the tests do not depend on the committed config


class FakeDetector:
    model_version = "damage-fake-0.0.0"

    def __init__(self, detections=()):
        self.detections = list(detections)

    def detect(self, img):
        return self.detections

    def warmup(self):
        pass


def photo(path, size=(640, 480), color=None, noise=True, exif_orientation=None):
    rng = np.random.default_rng(0)
    arr = rng.integers(60, 200, (size[1], size[0], 3), dtype=np.uint8) if noise else np.full((size[1], size[0], 3), color or 128, np.uint8)
    img = Image.fromarray(arr)
    if exif_orientation:
        exif = img.getexif()
        exif[274] = exif_orientation
        img.save(path, exif=exif)
    else:
        img.save(path)
    return path


DENT = RawDetection("dent", 0.81, (0.30, 0.50, 0.50, 0.70))      # area 0.20*0.20 = 0.04 -> minor
SCRATCH = RawDetection("scratch", 0.60, (0.10, 0.10, 0.60, 0.50))  # area 0.5*0.4 = 0.20 -> severe (>= 0.20)
WEAK = RawDetection("crack", 0.20, (0.0, 0.0, 0.1, 0.1))         # below the 0.35 threshold


def make_client(monkeypatch, detections=(), quality_thresholds=None):
    detector = FakeDetector(detections)
    monkeypatch.setattr(api, "load_detector", lambda: detector)
    monkeypatch.setattr(api.severity, "load_thresholds", lambda *a, **k: SEVERITY)
    monkeypatch.setattr(api.quality, "load_thresholds", lambda *a, **k: quality_thresholds)
    return TestClient(api.app), detector


def body(urls, request_id="req-1"):
    return {"requestId": request_id, "applicationId": "app-1",
            "images": [{"assetId": f"asset-{i}", "fileUrl": u} for i, u in enumerate(urls)]}


# ---------- pure functions ----------
def test_confidence_is_mean_score_when_detections_exist():
    assert image_confidence([0.8, 0.6], 0.2, []) == pytest.approx(0.7)


def test_confidence_without_detections_is_one_minus_best_candidate():
    assert image_confidence([], 0.30, []) == pytest.approx(0.70)
    assert image_confidence([], None, []) == pytest.approx(0.95)  # nothing above the 0.05 floor


def test_quality_flags_cap_the_confidence():
    assert image_confidence([0.9], None, ["blurry"]) == QUALITY_CAP
    assert image_confidence([0.4], None, ["blurry"]) == 0.4  # the cap never raises a score


def test_exif_rotation_is_applied_and_large_photos_are_shrunk(tmp_path):
    p = photo(tmp_path / "rot.jpg", size=(1200, 400), exif_orientation=6)  # 6 = rotate 90 degrees
    img, original = images.decode_and_prepare(p.read_bytes())
    assert original == (400, 1200) and max(img.size) == images.MAX_SIDE


def test_garbage_bytes_are_not_an_image():
    with pytest.raises(images.FileUnreachable):
        images.decode_and_prepare(b"this is not an image")


def test_quality_metrics_tell_sharp_dark_and_bright_apart():
    sharp = Image.fromarray(np.random.default_rng(1).integers(0, 255, (300, 300, 3), dtype=np.uint8))
    flat = Image.new("RGB", (300, 300), (20, 20, 20))
    white = Image.new("RGB", (300, 300), (255, 255, 255))
    assert quality.image_metrics(sharp)["sharpness"] > quality.image_metrics(flat)["sharpness"] == 0.0
    assert quality.image_metrics(flat)["brightness"] < 30
    assert quality.image_metrics(white)["saturated_fraction"] == 1.0


def test_quality_flags_follow_thresholds_and_calibration_writes_a_config(tmp_path):
    folder = tmp_path / "train"
    folder.mkdir()
    for i in range(20):
        photo(folder / f"{i}.jpg", size=(640, 480))
    cfg = quality.calibrate(folder, tmp_path / "q.json")
    loaded = quality.load_thresholds(tmp_path / "q.json")
    assert loaded["blurry_below"] == cfg["blurry_below"] and cfg["n_images"] == 20
    dark = quality.image_metrics(Image.new("RGB", (640, 480), (5, 5, 5)))
    assert "low_light" in quality.flags(dark, loaded) and "blurry" in quality.flags(dark, loaded)
    assert quality.flags(dark, None) == []  # no calibration: only the fixed low_resolution rule
    assert quality.flags(quality.image_metrics(Image.new("RGB", (100, 100)), (100, 100)), None) == ["low_resolution"]
    assert quality.load_thresholds(tmp_path / "missing.json") is None


# ---------- HTTP API ----------
def test_health(monkeypatch):
    client, _ = make_client(monkeypatch)
    with client as c:
        r = c.get("/health")
    assert r.status_code == 200
    assert r.json() == {"status": "ok", "service": "damage", "modelVersion": "damage-fake-0.0.0"}


def test_detect_returns_the_contract_shape(monkeypatch, tmp_path):
    client, _ = make_client(monkeypatch, [DENT, SCRATCH, WEAK])
    url = photo(tmp_path / "a.jpg").as_uri()
    with client as c:
        r = c.post("/v1/damage/detect", json=body([url]))
    assert r.status_code == 200
    out = r.json()
    assert out["requestId"] == "req-1" and out["applicationId"] == "app-1" and out["service"] == "damage"
    assert set(out) == {"requestId", "applicationId", "service", "modelVersion", "images", "summary", "confidence", "warnings"}
    img = out["images"][0]
    assert img["assetId"] == "asset-0" and img["qualityFlags"] == []
    dets = img["detections"]
    assert [d["label"] for d in dets] == ["dent", "scratch"]      # sorted by score; the 0.20 crack is below 0.35 and dropped
    for d in dets:
        assert set(d) == {"label", "part", "severity", "areaRatio", "bbox", "score"}
        assert d["part"] is None and len(d["bbox"]) == 4 and all(0 <= v <= 1 for v in d["bbox"])
        assert d["areaRatio"] == pytest.approx(d["bbox"][2] * d["bbox"][3], abs=1e-3)
    assert dets[0]["bbox"] == [0.3, 0.5, 0.2, 0.2] and dets[0]["severity"] == "minor"
    assert dets[1]["severity"] == "severe"
    assert out["summary"] == {"damageCount": 2, "overallSeverity": "severe", "affectedParts": []}
    assert img["confidence"] == pytest.approx((0.81 + 0.60) / 2, abs=1e-4) and out["confidence"] == img["confidence"]


def test_top_level_confidence_is_the_weakest_photo(monkeypatch, tmp_path):
    client, detector = make_client(monkeypatch, [DENT])
    good, small = photo(tmp_path / "g.jpg").as_uri(), photo(tmp_path / "s.jpg", size=(200, 150)).as_uri()  # 150 px < 320 px
    with client as c:
        out = c.post("/v1/damage/detect", json=body([good, small])).json()
    assert out["images"][0]["confidence"] == 0.81 and out["images"][1]["qualityFlags"] == ["low_resolution"]
    assert out["images"][1]["confidence"] == QUALITY_CAP and out["confidence"] == QUALITY_CAP
    assert "low_resolution_image" in out["warnings"] and "quality_checks_not_calibrated" in out["warnings"]


def test_no_damage_found(monkeypatch, tmp_path):
    client, _ = make_client(monkeypatch, [WEAK])
    with client as c:
        out = c.post("/v1/damage/detect", json=body([photo(tmp_path / "a.jpg").as_uri()])).json()
    assert out["images"][0]["detections"] == [] and out["summary"]["overallSeverity"] == "none"
    assert out["summary"]["damageCount"] == 0 and out["confidence"] == pytest.approx(0.8, abs=1e-4)  # 1 - 0.20


@pytest.mark.parametrize("payload", [
    {"requestId": "r", "applicationId": "a", "images": []},
    {"requestId": "r", "applicationId": "a", "images": [{"assetId": "x", "fileUrl": "file:///a.jpg"}] * 11},
    {"requestId": "r", "applicationId": "a", "images": [{"assetId": "x"}]},
    {"requestId": "r", "images": [{"assetId": "x", "fileUrl": "file:///a.jpg"}]},
])
def test_invalid_requests_give_422_invalid_input(monkeypatch, payload):
    client, _ = make_client(monkeypatch)
    with client as c:
        r = c.post("/v1/damage/detect", json=payload)
    assert r.status_code == 422 and r.json()["error"]["code"] == "invalid_input" and r.json()["error"]["message"]
    assert r.json()["requestId"] == ("r" if "requestId" in payload else None)


def test_unreachable_files_give_422_file_unreachable(monkeypatch, tmp_path):
    client, _ = make_client(monkeypatch, [DENT])
    notimage = tmp_path / "x.jpg"
    notimage.write_bytes(b"not an image")
    for url in [(tmp_path / "missing.jpg").as_uri(), notimage.as_uri(), "ftp://example.com/a.jpg"]:
        with client as c:
            r = c.post("/v1/damage/detect", json=body([url]))
        assert r.status_code == 422 and r.json()["error"]["code"] == "file_unreachable", url
        assert r.json()["error"]["message"].startswith("asset-0:") and r.json()["requestId"] == "req-1"


def test_file_urls_can_be_disabled_and_size_is_limited(monkeypatch, tmp_path):
    client, _ = make_client(monkeypatch, [DENT])
    url = photo(tmp_path / "a.jpg").as_uri()
    monkeypatch.setattr(api, "ALLOW_FILE_URLS", False)
    with client as c:
        assert c.post("/v1/damage/detect", json=body([url])).json()["error"]["code"] == "file_unreachable"
    monkeypatch.setattr(api, "ALLOW_FILE_URLS", True)
    monkeypatch.setattr(api, "MAX_BYTES", 1000)
    with client as c:
        assert "larger than" in c.post("/v1/damage/detect", json=body([url])).json()["error"]["message"]


def test_http_download_works(monkeypatch, tmp_path):
    photo(tmp_path / "web.jpg")
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(tmp_path))
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        client, _ = make_client(monkeypatch, [DENT])
        with client as c:
            r = c.post("/v1/damage/detect", json=body([f"http://127.0.0.1:{server.server_port}/web.jpg"]))
            missing = c.post("/v1/damage/detect", json=body([f"http://127.0.0.1:{server.server_port}/nope.jpg"]))
        assert r.status_code == 200 and r.json()["summary"]["damageCount"] == 1
        assert missing.status_code == 422 and missing.json()["error"]["code"] == "file_unreachable"
    finally:
        server.shutdown()


def test_upload_route(monkeypatch, tmp_path):
    client, _ = make_client(monkeypatch, [DENT])
    data = photo(tmp_path / "u.jpg").read_bytes()
    with client as c:
        ok = c.post("/v1/damage/detect/upload?requestId=r9", content=data, headers={"Content-Type": "application/octet-stream"})
        empty = c.post("/v1/damage/detect/upload", content=b"")
        junk = c.post("/v1/damage/detect/upload", content=b"hello")
        monkeypatch.setattr(api, "MAX_BYTES", 100)
        big = c.post("/v1/damage/detect/upload", content=data)
    assert ok.status_code == 200 and ok.json()["requestId"] == "r9" and ok.json()["images"][0]["assetId"] == "upload"
    assert empty.status_code == 422 and empty.json()["error"]["code"] == "invalid_input"
    assert junk.status_code == 422 and "not a readable image" in junk.json()["error"]["message"]
    assert big.status_code == 422 and "larger than" in big.json()["error"]["message"]


def test_detector_crash_gives_500_without_leaking_details(monkeypatch, tmp_path):
    client, detector = make_client(monkeypatch)
    detector.detect = lambda img: (_ for _ in ()).throw(RuntimeError("secret internal detail"))
    with client as c:
        r = c.post("/v1/damage/detect", json=body([photo(tmp_path / "a.jpg").as_uri()]))
    assert r.status_code == 500 and r.json()["error"]["code"] == "internal_error"
    assert "secret" not in r.json()["error"]["message"]


def test_engine_can_be_used_without_the_web_layer(tmp_path):
    engine = DamageEngine(FakeDetector([DENT]), SEVERITY)
    result = engine.analyse("a1", photo(tmp_path / "a.jpg").read_bytes())
    assert engine.respond("r", "a", [result])["summary"]["damageCount"] == 1
