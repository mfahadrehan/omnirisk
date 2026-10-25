"""Step 1 (laptop): verify the CarDD COCO data before converting or training on it.

What it checks, per COCO JSON file found under the data folder:
  * image / annotation counts and the class names (categories)
  * annotations per class
  * images listed in the JSON whose file is missing, unreadable, or has a different size
  * annotations that point to a non-existent image, have an empty/invalid box, or a box outside the image
  * images with no annotations
It also draws 6 sample images with their annotations so you can eyeball the labels.

Run (from ml-services, venv active):
    python -m src.damage.verify_data
    python -m src.damage.verify_data --root data/raw/cardd --full-decode   # slower: fully decode every image

Outputs (small, safe to commit): reports/damage/data_check.json, reports/damage/annotations_per_class.csv,
reports/damage/sample_annotations.png
"""
import argparse
import csv
import json
import random
from collections import Counter, defaultdict
from pathlib import Path

import matplotlib

matplotlib.use("Agg")  # draw to a file, no window needed
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import Polygon, Rectangle  # noqa: E402
from PIL import Image  # noqa: E402

IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".bmp"}
SEED = 42  # fixed so the 6 samples are the same every run
REPORT_DIR = Path("reports/damage")


def find_coco_files(root: Path) -> list[Path]:
    """Every .json under root that looks like COCO (has images, annotations, categories)."""
    found = []
    for path in sorted(root.rglob("*.json")):
        try:
            with open(path, encoding="utf-8") as f:
                data = json.load(f)
        except (json.JSONDecodeError, UnicodeDecodeError, OSError):
            continue
        if isinstance(data, dict) and {"images", "annotations", "categories"} <= data.keys():
            found.append(path)
    return found


def guess_split(path: Path) -> str:
    """train / val / test from the file name or a parent folder name; otherwise the file stem."""
    parts = [p.lower() for p in (path.stem, *path.parent.parts[-3:])]
    for split, words in {"train": ("train",), "val": ("val", "valid"), "test": ("test",)}.items():
        if any(w in part for part in parts for w in words):
            return split
    return path.stem


def index_images(root: Path) -> dict[str, list[Path]]:
    """file name -> all paths with that name under root (so we can detect duplicates too)."""
    index = defaultdict(list)
    for p in root.rglob("*"):
        if p.suffix.lower() in IMAGE_EXTENSIONS:
            index[p.name].append(p)
    return index


def check_one(json_path: Path, image_index: dict, full_decode: bool) -> dict:
    with open(json_path, encoding="utf-8") as f:
        coco = json.load(f)

    categories = {c["id"]: c["name"] for c in coco["categories"]}
    images = {im["id"]: im for im in coco["images"]}
    problems = defaultdict(list)

    if len(images) != len(coco["images"]):
        problems["duplicate_image_ids"].append(len(coco["images"]) - len(images))

    # Resolve each image file (by file name) and check it opens and matches the size in the JSON.
    resolved = {}
    for image_id, im in images.items():
        name = Path(im["file_name"]).name
        candidates = image_index.get(name, [])
        if not candidates:
            problems["missing_image_file"].append(im["file_name"])
            continue
        # If the same name exists in several folders, prefer the one whose folder matches the split.
        split_hint = guess_split(json_path)
        path = next((c for c in candidates if split_hint in [p.lower() for p in c.parts]), candidates[0])
        try:
            with Image.open(path) as img:
                if full_decode:
                    img.load()  # decode every pixel: catches truncated files
                w, h = img.size  # without --full-decode only the header is read (fast)
        except Exception as exc:  # noqa: BLE001 - we want to report any failure, not crash
            problems["unreadable_image"].append(f"{im['file_name']}: {exc}")
            continue
        if (w, h) != (im.get("width"), im.get("height")):
            problems["size_mismatch"].append(f"{im['file_name']}: file {w}x{h}, json {im.get('width')}x{im.get('height')}")
        resolved[image_id] = path

    per_class = Counter()
    annotated_images = set()
    areas = []
    n_polygons = n_rle = n_no_seg = 0
    for ann in coco["annotations"]:
        im = images.get(ann["image_id"])
        if im is None:
            problems["annotation_without_image"].append(ann.get("id"))
            continue
        if ann["category_id"] not in categories:
            problems["unknown_category"].append(ann.get("id"))
            continue
        per_class[categories[ann["category_id"]]] += 1
        annotated_images.add(ann["image_id"])
        x, y, w, h = ann["bbox"]  # COCO box: [x, y, width, height] in pixels, origin top-left
        if w <= 0 or h <= 0:
            problems["empty_box"].append(ann.get("id"))
        elif x < -1 or y < -1 or x + w > im["width"] + 1 or y + h > im["height"] + 1:
            problems["box_outside_image"].append(ann.get("id"))
        else:
            areas.append(w * h / (im["width"] * im["height"]))
        seg = ann.get("segmentation")
        if isinstance(seg, list) and seg:
            n_polygons += 1
        elif isinstance(seg, dict):
            n_rle += 1
        else:
            n_no_seg += 1

    no_ann = [images[i]["file_name"] for i in images if i not in annotated_images]
    areas.sort()
    return {
        "file": str(json_path),
        "split": guess_split(json_path),
        "images": len(images),
        "annotations": len(coco["annotations"]),
        "categories": categories,
        "annotations_per_class": {name: per_class.get(name, 0) for name in categories.values()},
        "images_without_annotations": len(no_ann),
        "segmentation": {"polygon": n_polygons, "rle": n_rle, "none": n_no_seg},
        "box_area_ratio": {  # box area / image area, for the severity heuristic in step 5
            "n": len(areas),
            "min": round(areas[0], 5) if areas else None,
            "median": round(areas[len(areas) // 2], 5) if areas else None,
            "max": round(areas[-1], 5) if areas else None,
        },
        "problems": {k: {"count": len(v), "examples": v[:5]} for k, v in problems.items()},
    }, coco, resolved


def draw_samples(results: list, out_path: Path, n: int = 6) -> None:
    """Draw n train (or first-split) images with boxes, mask outlines and class names."""
    rng = random.Random(SEED)
    result, coco, resolved = next((r for r in results if r[0]["split"] == "train"), results[0])
    categories = {c["id"]: c["name"] for c in coco["categories"]}
    by_image = defaultdict(list)
    for ann in coco["annotations"]:
        by_image[ann["image_id"]].append(ann)

    # Prefer images that show different classes, so the 6 samples are not all dents.
    candidates = [i for i in by_image if i in resolved]
    rng.shuffle(candidates)
    chosen, seen = [], set()
    for image_id in candidates:
        classes = {categories[a["category_id"]] for a in by_image[image_id]}
        if classes - seen:
            chosen.append(image_id)
            seen |= classes
        if len(chosen) == n:
            break
    for image_id in candidates:  # top up if there were fewer than n distinct-class images
        if len(chosen) == n:
            break
        if image_id not in chosen:
            chosen.append(image_id)

    colors = plt.get_cmap("tab10")
    fig, axes = plt.subplots(2, 3, figsize=(15, 9))
    for ax, image_id in zip(axes.ravel(), chosen):
        ax.imshow(Image.open(resolved[image_id]).convert("RGB"))
        for ann in by_image[image_id]:
            color = colors(ann["category_id"] % 10)
            x, y, w, h = ann["bbox"]
            ax.add_patch(Rectangle((x, y), w, h, fill=False, edgecolor=color, linewidth=2))
            seg = ann.get("segmentation")
            if isinstance(seg, list):
                for poly in seg:
                    if len(poly) >= 6:
                        pts = [(poly[i], poly[i + 1]) for i in range(0, len(poly) - 1, 2)]
                        ax.add_patch(Polygon(pts, fill=True, alpha=0.25, facecolor=color, edgecolor=color))
            ax.text(x, max(y - 4, 10), categories[ann["category_id"]], color="white", fontsize=9,
                    bbox={"facecolor": color, "alpha": 0.8, "pad": 1})
        ax.set_title(Path(resolved[image_id]).name, fontsize=9)
        ax.axis("off")
    for ax in axes.ravel()[len(chosen):]:
        ax.axis("off")
    fig.suptitle("CarDD samples from the train split: boxes and mask outlines as annotated", fontsize=12)
    fig.tight_layout()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_path, dpi=90)
    plt.close(fig)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--root", default="data/raw/cardd", help="folder that contains the CarDD images and COCO JSON files")
    parser.add_argument("--full-decode", action="store_true", help="fully decode every image (slower, finds truncated files)")
    args = parser.parse_args()

    root = Path(args.root)
    if not root.exists():
        raise SystemExit(f"Folder not found: {root.resolve()}\nExtract CarDD there first (see the extraction note).")

    print(f"Looking in {root.resolve()} ...")
    coco_files = find_coco_files(root)
    if not coco_files:
        raise SystemExit("No COCO JSON files (with images/annotations/categories) found under that folder.")
    image_index = index_images(root)
    print(f"Found {len(coco_files)} COCO file(s) and {sum(len(v) for v in image_index.values())} image files.\n")

    results = [check_one(p, image_index, args.full_decode) for p in coco_files]

    for r, _, _ in results:
        print(f"=== {r['file']}  (split guessed as: {r['split']})")
        print(f"  images: {r['images']}   annotations: {r['annotations']}   images without annotations: {r['images_without_annotations']}")
        print(f"  categories (id -> name): {r['categories']}")
        print(f"  annotations per class: {r['annotations_per_class']}")
        print(f"  segmentation: {r['segmentation']}   box area / image area: {r['box_area_ratio']}")
        if r["problems"]:
            for kind, info in r["problems"].items():
                print(f"  PROBLEM {kind}: {info['count']}  e.g. {info['examples']}")
        else:
            print("  no problems found")
        print()

    # Check that the class lists agree across the files and that images are not shared between splits.
    name_sets = {tuple(sorted(r["categories"].values())) for r, _, _ in results}
    if len(name_sets) > 1:
        print("WARNING: the category lists differ between the JSON files.")
    names_per_file = [{Path(im["file_name"]).name for im in coco["images"]} for _, coco, _ in results]
    for i in range(len(results)):
        for j in range(i + 1, len(results)):
            overlap = names_per_file[i] & names_per_file[j]
            if overlap:
                print(f"WARNING: {len(overlap)} image file names appear in both {results[i][0]['split']} and {results[j][0]['split']} (possible leakage), e.g. {sorted(overlap)[:3]}")

    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    with open(REPORT_DIR / "data_check.json", "w", encoding="utf-8") as f:
        json.dump([r for r, _, _ in results], f, indent=2)
    classes = sorted({c for r, _, _ in results for c in r["categories"].values()})
    with open(REPORT_DIR / "annotations_per_class.csv", "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["split", "images", "annotations", *classes])
        for r, _, _ in results:
            writer.writerow([r["split"], r["images"], r["annotations"], *[r["annotations_per_class"].get(c, 0) for c in classes]])

    draw_samples(results, REPORT_DIR / "sample_annotations.png")
    print(f"Saved: {REPORT_DIR / 'data_check.json'}, {REPORT_DIR / 'annotations_per_class.csv'}, {REPORT_DIR / 'sample_annotations.png'}")


if __name__ == "__main__":
    main()
