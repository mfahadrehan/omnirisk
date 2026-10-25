"""Unit tests for the evaluation helpers, on tiny hand-made cases (no model needed)."""
import numpy as np
import pytest
from PIL import Image

from src.damage import eval_utils as eu

NAMES = ["dent", "scratch", "crack"]


def img(gt, pred):
    """gt: [(cls, box)], pred: [(cls, conf, box)]"""
    return {
        "gt_cls": np.array([g[0] for g in gt], dtype=int), "gt_box": np.array([g[1] for g in gt], dtype=float).reshape(-1, 4),
        "pred_cls": np.array([p[0] for p in pred], dtype=int), "pred_conf": np.array([p[1] for p in pred], dtype=float),
        "pred_box": np.array([p[2] for p in pred], dtype=float).reshape(-1, 4),
    }


A, B = [0, 0, 100, 100], [200, 200, 300, 300]


def test_iou_known_values():
    assert eu.iou_matrix(np.array([A]), np.array([A]))[0, 0] == pytest.approx(1.0)
    assert eu.iou_matrix(np.array([A]), np.array([B]))[0, 0] == 0.0
    half = eu.iou_matrix(np.array([[0, 0, 100, 100]]), np.array([[50, 0, 150, 100]]))[0, 0]
    assert half == pytest.approx(1 / 3, abs=1e-3)  # overlap 5000, union 15000


def test_perfect_detection():
    cm, per = eu.evaluate([img([(0, A), (1, B)], [(0, 0.9, A), (1, 0.8, B)])], 0.25, 3)
    assert cm[0, 0] == 1 and cm[1, 1] == 1 and cm.sum() == 2
    assert per[0] == {"n_gt": 2, "n_missed": 0, "n_false_pos": 0, "n_wrong_class": 0}


def test_missed_damage_counts_as_background_column():
    cm, per = eu.evaluate([img([(0, A)], [])], 0.25, 3)
    assert cm[0, 3] == 1 and per[0]["n_missed"] == 1


def test_false_positive_counts_as_background_row():
    cm, per = eu.evaluate([img([], [(2, 0.9, A)])], 0.25, 3)
    assert cm[3, 2] == 1 and per[0]["n_false_pos"] == 1


def test_wrong_class_is_a_miss_for_true_class_and_fp_for_predicted_class():
    cm, per = eu.evaluate([img([(0, A)], [(1, 0.9, A)])], 0.25, 3)
    assert cm[0, 1] == 1 and per[0]["n_wrong_class"] == 1
    table = {r["class"]: r for r in eu.per_class_table(cm, NAMES)}
    assert table["dent"]["FN"] == 1 and table["scratch"]["FP"] == 1


def test_threshold_filters_low_confidence_predictions():
    images = [img([(0, A)], [(0, 0.2, A)])]
    assert eu.evaluate(images, 0.1, 3)[0][0, 0] == 1  # kept: a hit
    assert eu.evaluate(images, 0.5, 3)[0][0, 3] == 1  # filtered out: now a miss


def test_same_class_ground_truth_is_preferred_when_two_overlap():
    # two ground truths on the same area: the prediction should take the one with its own class
    cm, _ = eu.evaluate([img([(0, A), (1, A)], [(1, 0.9, A)])], 0.25, 3)
    assert cm[1, 1] == 1 and cm[0, 3] == 1


def test_overall_and_best_threshold():
    images = [img([(0, A)], [(0, 0.9, A), (1, 0.3, B)])]  # one hit at 0.9, one false alarm at 0.3
    rows = eu.threshold_search(images, [0.1, 0.5], 3)
    assert rows[0]["FP"] == 1 and rows[1]["FP"] == 0
    assert eu.best_threshold(rows) == 0.5  # higher F1 once the false alarm is filtered out


def test_read_labels_and_collect_from_results(tmp_path):
    (tmp_path / "a.txt").write_text("0 0.5 0.5 0.2 0.4\n")
    Image.new("RGB", (100, 50)).save(tmp_path / "a.jpg")

    class T:  # minimal stand-in for a torch tensor
        def __init__(self, a): self.a = np.array(a)
        def cpu(self): return self
        def numpy(self): return self.a

    class R:
        path = str(tmp_path / "a.jpg")
        orig_shape = (50, 100)  # height, width
        class boxes:
            cls, conf, xyxy = T([0]), T([0.9]), T([[40, 15, 60, 35]])

    (im,) = eu.collect_from_results([R], tmp_path)
    assert im["gt_box"][0] == pytest.approx([40, 15, 60, 35])  # 0.5 +/- 0.1 of 100 wide, 0.5 +/- 0.2 of 50 high
    cm, _ = eu.evaluate([im], 0.25, 3)
    assert cm[0, 0] == 1


def test_plots_are_written(tmp_path):
    Image.new("RGB", (300, 300), (120, 120, 120)).save(tmp_path / "x.jpg")
    cm, _ = eu.evaluate([img([(0, A)], [(0, 0.9, A)])], 0.25, 3)
    eu.plot_confusion(cm, NAMES, tmp_path / "cm.png", "test")
    item = {**img([(0, A)], [(1, 0.9, A)]), "path": str(tmp_path / "x.jpg"), "title": "WRONG CLASS"}
    eu.draw_examples([item, item], NAMES, tmp_path / "ex.png", 0.25)
    assert (tmp_path / "cm.png").stat().st_size > 1000 and (tmp_path / "ex.png").stat().st_size > 1000


def test_pick_examples_is_deterministic_and_covers_each_kind():
    images = [img([(0, A), (1, B)], [(0, 0.9, A), (1, 0.9, B)])] * 4              # correct
    images += [img([(0, A)], [])] * 3                                                # missed
    images += [img([(0, A)], [(1, 0.9, A)])] * 3                                     # wrong class
    images += [img([(0, A)], [(0, 0.9, A), (2, 0.9, B)])] * 3                        # false positive
    _, per = zip(*[eu.evaluate([im], 0.25, 3) for im in images])
    per = [p[0] for p in per]
    first = eu.pick_examples(images, per, k=2, seed=42)
    assert [x["title"] for x in first] == ["MISSED"] * 2 + ["WRONG CLASS"] * 2 + ["FALSE POSITIVE"] * 2 + ["CORRECT"] * 2
    again = eu.pick_examples(images, per, k=2, seed=42)
    assert [x["title"] for x in first] == [x["title"] for x in again]
