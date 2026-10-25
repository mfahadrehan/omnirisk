"""Evaluation helpers for the damage detector (numpy + matplotlib only, no torch needed).

Used by notebooks/eval_damage.ipynb on Colab, and unit-tested on the laptop (tests/test_eval_utils.py).

Why custom code on top of Ultralytics' own validation?
  * Ultralytics reports precision/recall at the confidence that maximises F1 ON THE SET BEING EVALUATED.
    On the test split that would be choosing the operating point with test labels (optimistic).
  * Here the confidence threshold is chosen on the VALIDATION split, then applied unchanged to the test split.
  * The same matching also gives the confusion matrix and the failure cases (missed / wrong class / false positive).

Matching rule (IoU >= 0.5, standard):
  predictions are processed from most to least confident; each takes the best-overlapping unmatched
  ground-truth box, preferring one of the same class. Same class = true positive. Different class = wrong class.
  A prediction with no overlapping ground truth = false positive. A ground truth nobody matched = missed.
  A wrong-class match counts as a miss for the true class AND a false positive for the predicted class.
"""
import random
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
from matplotlib.patches import Rectangle  # noqa: E402
from PIL import Image  # noqa: E402


# ---------- reading data ----------
def read_yolo_labels(path) -> np.ndarray:
    """YOLO label file -> array (n, 5) of [class, cx, cy, w, h], coordinates normalised 0-1."""
    rows = []
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        parts = line.split()
        if len(parts) == 5:
            rows.append([float(x) for x in parts])
    return np.array(rows, dtype=float).reshape(-1, 5)


def xywhn_to_xyxy(boxes: np.ndarray, width: int, height: int) -> np.ndarray:
    if len(boxes) == 0:
        return np.zeros((0, 4))
    cx, cy, w, h = boxes.T
    return np.stack([(cx - w / 2) * width, (cy - h / 2) * height, (cx + w / 2) * width, (cy + h / 2) * height], axis=1)


def collect_from_results(results, label_dir) -> list[dict]:
    """Turn Ultralytics predict() results into the plain dicts used below, paired with the YOLO ground truth."""
    images = []
    for r in results:
        height, width = r.orig_shape
        labels = read_yolo_labels(Path(label_dir) / f"{Path(r.path).stem}.txt")
        images.append({
            "path": str(r.path),
            "gt_cls": labels[:, 0].astype(int),
            "gt_box": xywhn_to_xyxy(labels[:, 1:5], width, height),
            "pred_cls": r.boxes.cls.cpu().numpy().astype(int),
            "pred_box": r.boxes.xyxy.cpu().numpy().reshape(-1, 4),
            "pred_conf": r.boxes.conf.cpu().numpy(),
        })
    return images


# ---------- matching ----------
def iou_matrix(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    """IoU between every box in a (n, 4) and every box in b (m, 4); boxes are [x1, y1, x2, y2]."""
    if len(a) == 0 or len(b) == 0:
        return np.zeros((len(a), len(b)))
    ix1 = np.maximum(a[:, None, 0], b[None, :, 0])
    iy1 = np.maximum(a[:, None, 1], b[None, :, 1])
    ix2 = np.minimum(a[:, None, 2], b[None, :, 2])
    iy2 = np.minimum(a[:, None, 3], b[None, :, 3])
    inter = np.clip(ix2 - ix1, 0, None) * np.clip(iy2 - iy1, 0, None)
    area_a = (a[:, 2] - a[:, 0]) * (a[:, 3] - a[:, 1])
    area_b = (b[:, 2] - b[:, 0]) * (b[:, 3] - b[:, 1])
    return inter / (area_a[:, None] + area_b[None, :] - inter + 1e-9)


def match_image(gt_cls, gt_box, pred_cls, pred_box, pred_conf, iou_thr=0.5):
    """Returns (pairs [(gt_idx, pred_idx)], false_positive pred indices, missed gt indices)."""
    ious = iou_matrix(pred_box, gt_box)
    taken = np.zeros(len(gt_cls), dtype=bool)
    pairs, false_pos = [], []
    for p in np.argsort(-pred_conf):
        candidates = np.where((ious[p] >= iou_thr) & ~taken)[0] if len(gt_cls) else np.array([], dtype=int)
        if len(candidates) == 0:
            false_pos.append(int(p))
            continue
        same = candidates[gt_cls[candidates] == pred_cls[p]]
        pool = same if len(same) else candidates  # prefer the ground truth of the same class
        g = int(pool[np.argmax(ious[p, pool])])
        taken[g] = True
        pairs.append((g, int(p)))
    return pairs, false_pos, [int(g) for g in np.where(~taken)[0]]


def evaluate(images: list[dict], thr: float, n_classes: int, iou_thr: float = 0.5):
    """Confusion matrix at one confidence threshold.
    cm[true, predicted], with index n_classes = background (row: false positive, column: missed).
    Also returns per-image error counts, used to pick failure examples."""
    cm = np.zeros((n_classes + 1, n_classes + 1), dtype=int)
    per_image = []
    for im in images:
        keep = im["pred_conf"] >= thr
        pc, pb, pf = im["pred_cls"][keep], im["pred_box"][keep], im["pred_conf"][keep]
        pairs, false_pos, missed = match_image(im["gt_cls"], im["gt_box"], pc, pb, pf, iou_thr)
        for g, p in pairs:
            cm[im["gt_cls"][g], pc[p]] += 1
        for p in false_pos:
            cm[n_classes, pc[p]] += 1
        for g in missed:
            cm[im["gt_cls"][g], n_classes] += 1
        per_image.append({"n_gt": len(im["gt_cls"]), "n_missed": len(missed), "n_false_pos": len(false_pos),
                          "n_wrong_class": sum(int(im["gt_cls"][g] != pc[p]) for g, p in pairs)})
    return cm, per_image


def per_class_table(cm: np.ndarray, names: list[str]) -> list[dict]:
    rows = []
    for c, name in enumerate(names):
        tp = int(cm[c, c])
        fn = int(cm[c, :].sum() - tp)   # includes wrong-class matches and misses
        fp = int(cm[:, c].sum() - tp)   # includes wrong-class matches from other classes
        rows.append({"class": name, "instances": tp + fn, "TP": tp, "FP": fp, "FN": fn,
                     "precision": tp / (tp + fp) if tp + fp else None,
                     "recall": tp / (tp + fn) if tp + fn else None})
    return rows


def overall(cm: np.ndarray) -> dict:
    """Micro-averaged precision / recall / F1 over all classes."""
    nc = cm.shape[0] - 1
    tp = int(np.trace(cm[:nc, :nc]))
    fp = int(cm[:, :nc].sum() - tp)
    fn = int(cm[:nc, :].sum() - tp)
    p = tp / (tp + fp) if tp + fp else 0.0
    r = tp / (tp + fn) if tp + fn else 0.0
    return {"TP": tp, "FP": fp, "FN": fn, "precision": p, "recall": r, "f1": 2 * p * r / (p + r) if p + r else 0.0}


def threshold_search(images: list[dict], thresholds, n_classes: int) -> list[dict]:
    """Overall precision / recall / F1 for each candidate confidence threshold."""
    rows = []
    for t in thresholds:
        cm, _ = evaluate(images, t, n_classes)
        rows.append({"threshold": round(float(t), 3), **overall(cm)})
    return rows


def best_threshold(rows: list[dict]) -> float:
    return max(rows, key=lambda r: r["f1"])["threshold"]


def pick_examples(images: list[dict], per_image: list[dict], k: int = 2, seed: int = 42) -> list[dict]:
    """k images of each kind: MISSED, WRONG CLASS, FALSE POSITIVE, CORRECT (4k in total).
    Chosen at random with a fixed seed, not hand-picked, so the failures are not cherry-picked.
    Prefers images with only that one kind of error; falls back to any image with that error."""
    rng = random.Random(seed)
    kinds = {"MISSED": "n_missed", "WRONG CLASS": "n_wrong_class", "FALSE POSITIVE": "n_false_pos"}
    chosen, used = [], set()
    for title, key in kinds.items():
        others = [v for kk, v in kinds.items() if kk != title]
        pure = [i for i, p in enumerate(per_image) if p[key] > 0 and all(p[o] == 0 for o in others)]
        anyone = [i for i, p in enumerate(per_image) if p[key] > 0 and i not in pure]
        picks = rng.sample(pure, min(k, len(pure)))
        picks += rng.sample(anyone, min(k - len(picks), len(anyone)))
        chosen += [(i, title) for i in picks if i not in used]
        used.update(picks)
    good = [i for i, p in enumerate(per_image) if p["n_gt"] >= 2 and p["n_missed"] == p["n_wrong_class"] == p["n_false_pos"] == 0]
    chosen += [(i, "CORRECT") for i in rng.sample(good, min(k, len(good)))]
    return [{**images[i], "title": title} for i, title in chosen]


# ---------- plots ----------
def plot_confusion(cm: np.ndarray, names: list[str], out_path, title: str) -> None:
    labels = names + ["background"]
    norm = cm / np.maximum(cm.sum(axis=1, keepdims=True), 1)  # colour = share of each true-class row
    fig, ax = plt.subplots(figsize=(8, 7))
    ax.imshow(norm, cmap="Blues", vmin=0, vmax=1)
    for i in range(cm.shape[0]):
        for j in range(cm.shape[1]):
            ax.text(j, i, str(cm[i, j]), ha="center", va="center", fontsize=9, color="white" if norm[i, j] > 0.5 else "black")
    ax.set_xticks(range(len(labels)), labels, rotation=45, ha="right")
    ax.set_yticks(range(len(labels)), labels)
    ax.set_xlabel("predicted (background = missed damage)")
    ax.set_ylabel("true (background = false alarm)")
    ax.set_title(title)
    fig.tight_layout()
    Path(out_path).parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_path, dpi=110)
    plt.close(fig)


def _draw(ax, image, boxes, classes, names, confs=None):
    ax.imshow(image)
    colors = plt.get_cmap("tab10")
    for k, (box, c) in enumerate(zip(boxes, classes)):
        x1, y1, x2, y2 = box
        ax.add_patch(Rectangle((x1, y1), x2 - x1, y2 - y1, fill=False, edgecolor=colors(int(c) % 10), linewidth=2))
        text = names[int(c)] + (f" {confs[k]:.2f}" if confs is not None else "")
        ax.text(x1, max(y1 - 4, 10), text, color="white", fontsize=7, bbox={"facecolor": colors(int(c) % 10), "alpha": 0.85, "pad": 1})
    ax.axis("off")


def draw_examples(items: list[dict], names: list[str], out_path, thr: float) -> None:
    """Each item gets two panels: ground truth (left) and predictions at the threshold (right). Two items per row."""
    rows = (len(items) + 1) // 2
    fig, axes = plt.subplots(rows, 4, figsize=(18, 4.2 * rows), squeeze=False)
    for ax in axes.ravel():
        ax.axis("off")
    for n, it in enumerate(items):
        r, c = divmod(n, 2)
        img = Image.open(it["path"]).convert("RGB")
        keep = it["pred_conf"] >= thr
        _draw(axes[r, 2 * c], img, it["gt_box"], it["gt_cls"], names)
        _draw(axes[r, 2 * c + 1], img, it["pred_box"][keep], it["pred_cls"][keep], names, it["pred_conf"][keep])
        axes[r, 2 * c].set_title(f"{it['title']}\n{Path(it['path']).name}: ground truth", fontsize=9)
        axes[r, 2 * c + 1].set_title(f"predictions (conf >= {thr})", fontsize=9)
    fig.tight_layout()
    Path(out_path).parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_path, dpi=80)
    plt.close(fig)
