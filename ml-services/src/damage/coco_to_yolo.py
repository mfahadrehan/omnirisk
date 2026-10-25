"""Step 2 (laptop): convert CarDD (COCO format) to the YOLO *detection* format Ultralytics expects.

Why detection (boxes) and not segmentation (masks)?
  * The API contract needs a box (`bbox`) and an area ratio per detection, not a mask.
  * Box training is lighter and more reliable on a free Colab/Kaggle T4 (segmentation adds a mask head,
    more GPU memory, slower epochs and larger label files).
  * Trade-off: a box is looser than the mask (see the diagonal scratch in the samples), so box-based area
    overestimates the damaged area. We accept that, use the SAME box-based area for severity in training
    statistics and at inference, and state it as a limitation. Segmentation is a possible Day-4+ stretch.

What it does
  * keeps the original train / val / test split (instances_{train,val,test}2017.json)
  * writes  <out>/images/<split>/*.jpg , <out>/labels/<split>/*.txt , <out>/data.yaml
  * label line:  class cx cy w h   (all normalised 0-1; class ids 0..5 in COCO-id order)
  * re-encodes each image WITHOUT EXIF and with the longest side capped at --max-side (default 960).
    This makes the upload smaller and, importantly, avoids EXIF-rotation mismatches: COCO boxes are in raw
    pixel orientation, and OpenCV (used by Ultralytics) would otherwise rotate some photos first.
  * self-checks the result: label counts per class must equal the COCO annotation counts
  * zips everything into one file for upload to Google Drive

Run (from ml-services, venv active):
    python -m src.damage.coco_to_yolo
    python -m src.damage.coco_to_yolo --max-side 0      # keep original resolution (bigger zip)
"""
import argparse
import json
import shutil
import zipfile
from collections import Counter
from pathlib import Path

from PIL import Image

from .verify_data import find_coco_files, guess_split, index_images

EXIF_ORIENTATION = 274
SPLITS = ("train", "val", "test")


def pick_image(candidates: list[Path], split: str) -> Path:
    """If a file name exists in several folders, prefer the folder that matches the split."""
    for c in candidates:
        if any(part.lower().startswith(split) for part in c.parts):
            return c
    return candidates[0]


def save_image(src: Path, dst: Path, max_side: int) -> tuple[int, bool]:
    """Re-encode as JPEG without EXIF, shrinking if the longest side is above max_side.
    Returns (EXIF orientation tag, was_resized). Pixels are NOT rotated: boxes are in raw orientation."""
    with Image.open(src) as im:
        orientation = im.getexif().get(EXIF_ORIENTATION, 1)
        w, h = im.size
        im = im.convert("RGB")
        resized = bool(max_side) and max(w, h) > max_side
        if resized:
            scale = max_side / max(w, h)
            im = im.resize((round(w * scale), round(h * scale)), Image.LANCZOS)
        im.save(dst, "JPEG", quality=95)  # no exif= argument, so no EXIF is written
    return orientation, resized


def convert_split(split: str, json_path: Path, image_index: dict, out: Path, max_side: int, class_index: dict) -> dict:
    with open(json_path, encoding="utf-8") as f:
        coco = json.load(f)
    img_dir, lbl_dir = out / "images" / split, out / "labels" / split
    img_dir.mkdir(parents=True, exist_ok=True)
    lbl_dir.mkdir(parents=True, exist_ok=True)

    anns_by_image = {}
    for ann in coco["annotations"]:
        anns_by_image.setdefault(ann["image_id"], []).append(ann)

    stats = Counter()
    written_per_class = Counter()
    seen_stems = set()
    for im in coco["images"]:
        candidates = image_index.get(Path(im["file_name"]).name)
        if not candidates:
            raise FileNotFoundError(f"image listed in {json_path.name} not found: {im['file_name']}")
        src = pick_image(candidates, split)
        stem = src.stem
        if stem in seen_stems:
            raise ValueError(f"two images share the name {stem} in split {split}")
        seen_stems.add(stem)

        orientation, resized = save_image(src, img_dir / f"{stem}.jpg", max_side)
        stats["images"] += 1
        stats["exif_rotated_originals"] += int(orientation != 1)
        stats["resized"] += int(resized)

        W, H = im["width"], im["height"]
        lines = []
        for ann in anns_by_image.get(im["id"], []):
            if ann.get("iscrowd", 0):
                stats["skipped_crowd"] += 1
                continue
            x, y, w, h = ann["bbox"]  # COCO: top-left x, y, width, height in pixels
            x2, y2 = min(x + w, W), min(y + h, H)  # clip to the image
            x, y = max(x, 0), max(y, 0)
            if x2 - x <= 0 or y2 - y <= 0:
                stats["skipped_empty_box"] += 1
                continue
            stats["boxes_clipped"] += int(x2 - x < w - 1e-6 or y2 - y < h - 1e-6 or x > ann["bbox"][0])
            cls = class_index[ann["category_id"]]
            cx, cy, bw, bh = (x + x2) / 2 / W, (y + y2) / 2 / H, (x2 - x) / W, (y2 - y) / H
            lines.append(f"{cls} {cx:.6f} {cy:.6f} {bw:.6f} {bh:.6f}")
            written_per_class[cls] += 1
        (lbl_dir / f"{stem}.txt").write_text("\n".join(lines) + ("\n" if lines else ""), encoding="utf-8")
        stats["images_without_labels"] += int(not lines)

    stats["labels"] = sum(written_per_class.values())
    return {"stats": dict(stats), "per_class": dict(written_per_class), "coco_annotations": len(coco["annotations"])}


def self_check(out: Path, split: str, expected_per_class: dict[int, int]) -> None:
    """Read the label files back from disk and compare with the COCO counts (not with our own counters)."""
    found, bad = Counter(), 0
    for txt in (out / "labels" / split).glob("*.txt"):
        for line in txt.read_text(encoding="utf-8").splitlines():
            cls, *vals = line.split()
            nums = [float(v) for v in vals]
            bad += int(len(nums) != 4 or any(not 0 <= v <= 1 for v in nums))
            found[int(cls)] += 1
        if not (out / "images" / split / f"{txt.stem}.jpg").exists():
            raise AssertionError(f"label without image: {txt}")
    n_img, n_lbl = len(list((out / "images" / split).glob("*.jpg"))), len(list((out / "labels" / split).glob("*.txt")))
    assert n_img == n_lbl, f"{split}: {n_img} images but {n_lbl} label files"
    assert bad == 0, f"{split}: {bad} label lines with values outside 0-1"
    assert dict(found) == expected_per_class, f"{split}: label counts {dict(found)} != COCO counts {expected_per_class}"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--root", default="data/raw/cardd", help="folder with the extracted CarDD_COCO data")
    parser.add_argument("--out", default="data/yolo/cardd_det", help="output dataset folder")
    parser.add_argument("--max-side", type=int, default=960, help="cap on the longest image side in pixels; 0 = keep original")
    parser.add_argument("--force", action="store_true", help="delete the output folder first if it exists")
    args = parser.parse_args()

    root, out = Path(args.root), Path(args.out)
    if out.exists():
        if not args.force:
            raise SystemExit(f"{out} already exists. Use --force to rebuild it.")
        shutil.rmtree(out)

    files = {guess_split(p): p for p in find_coco_files(root)}
    missing = [s for s in SPLITS if s not in files]
    if missing:
        raise SystemExit(f"No COCO JSON found for split(s): {missing}. Run verify_data first.")

    # Class ids: COCO ids (1..6) -> YOLO ids (0..5), same order, names from the train JSON.
    with open(files["train"], encoding="utf-8") as f:
        cats = sorted(json.load(f)["categories"], key=lambda c: c["id"])
    class_index = {c["id"]: i for i, c in enumerate(cats)}
    names = [c["name"].replace(" ", "_") for c in cats]  # snake_case labels for the contract
    print("Classes:", dict(enumerate(names)))

    image_index = index_images(root)
    report = {"classes": dict(enumerate(names)), "max_side": args.max_side, "splits": {}}
    for split in SPLITS:
        print(f"Converting {split} ...")
        result = convert_split(split, files[split], image_index, out, args.max_side, class_index)
        with open(files[split], encoding="utf-8") as f:
            coco = json.load(f)
        expected = Counter(class_index[a["category_id"]] for a in coco["annotations"] if not a.get("iscrowd", 0))
        self_check(out, split, dict(expected))
        report["splits"][split] = result
        print(f"  {result['stats']}")

    # data.yaml has no `path:` key, so Ultralytics resolves the folders relative to this file's location.
    # That makes the same file work on the laptop, Colab and Kaggle.
    yaml_lines = ["# CarDD converted to YOLO detection format (see src/damage/coco_to_yolo.py)",
                  "# CarDD: Wang, Li and Wu, IEEE Trans. Intelligent Transportation Systems, 2023. Non-commercial research use only.",
                  "train: images/train", "val: images/val", "test: images/test", f"nc: {len(names)}", "names:"]
    yaml_lines += [f"  {i}: {n}" for i, n in enumerate(names)]
    (out / "data.yaml").write_text("\n".join(yaml_lines) + "\n", encoding="utf-8")

    report_dir = Path("reports/damage")
    report_dir.mkdir(parents=True, exist_ok=True)
    (report_dir / "yolo_conversion.json").write_text(json.dumps(report, indent=2), encoding="utf-8")

    # One zip uploads much faster than thousands of files. images/, labels/ and data.yaml sit at the zip root.
    zip_path = out.with_suffix(".zip")
    print(f"Zipping to {zip_path} ...")
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED, compresslevel=1) as z:
        for p in sorted(out.rglob("*")):
            if p.is_file():
                z.write(p, p.relative_to(out).as_posix())
    print(f"Self-check passed for all splits. Zip size: {zip_path.stat().st_size / 1e6:.0f} MB")
    print("Saved: reports/damage/yolo_conversion.json")


if __name__ == "__main__":
    main()
