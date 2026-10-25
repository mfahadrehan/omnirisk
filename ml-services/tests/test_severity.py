"""Tests for the severity heuristic, on small hand-made inputs."""
import json

import numpy as np
import pytest

from src.damage import severity as sv


def test_thresholds_are_the_terciles():
    t1, t2 = sv.compute_thresholds(np.linspace(0, 1, 1001))  # uniform 0..1 -> terciles at 1/3 and 2/3
    assert t1 == pytest.approx(1 / 3, abs=1e-3) and t2 == pytest.approx(2 / 3, abs=1e-3)


@pytest.mark.parametrize("area,expected", [(0.0, "minor"), (0.0999, "minor"), (0.10, "moderate"),
                                           (0.2999, "moderate"), (0.30, "severe"), (1.0, "severe")])
def test_severity_boundaries(area, expected):
    assert sv.severity_from_area(area, (0.10, 0.30)) == expected


def test_severity_never_decreases_with_area():
    order = [sv.LABELS.index(sv.severity_from_area(a, (0.05, 0.2))) for a in np.linspace(0, 1, 200)]
    assert order == sorted(order)


def test_overall_severity_is_the_highest_or_none():
    assert sv.overall_severity([]) == "none"
    assert sv.overall_severity(["minor", "severe", "moderate"]) == "severe"
    assert sv.overall_severity(["minor", "minor"]) == "minor"


def test_load_train_boxes_uses_w_times_h(tmp_path):
    (tmp_path / "a.txt").write_text("0 0.5 0.5 0.5 0.4\n3 0.5 0.5 1.0 1.0\n")
    (tmp_path / "b.txt").write_text("")  # image without boxes
    classes, areas = sv.load_train_boxes(tmp_path)
    assert classes.tolist() == [0, 3] and areas.tolist() == pytest.approx([0.2, 1.0])


def test_main_writes_config_that_load_thresholds_reads(tmp_path, monkeypatch):
    rng = np.random.default_rng(0)
    for i in range(30):
        lines = [f"{rng.integers(0, 6)} 0.5 0.5 {w:.4f} {h:.4f}" for w, h in rng.uniform(0.05, 0.9, size=(3, 2))]
        (tmp_path / f"{i}.txt").write_text("\n".join(lines) + "\n")
    out, rep = tmp_path / "cfg.json", tmp_path / "rep"
    monkeypatch.setattr("sys.argv", ["severity", "--labels", str(tmp_path), "--config-out", str(out), "--report-dir", str(rep)])
    sv.main()
    cfg = json.loads(out.read_text())
    assert cfg["n_boxes"] == 90 and "HEURISTIC" in cfg["NOTE"]
    t1, t2 = sv.load_thresholds(out)
    assert 0 < t1 < t2 <= 1
    assert (rep / "severity_distribution.csv").exists() and (rep / "severity_areas.png").exists()


def test_missing_config_gives_a_clear_error(tmp_path):
    with pytest.raises(FileNotFoundError, match="python -m src.damage.severity"):
        sv.load_thresholds(tmp_path / "nope.json")
