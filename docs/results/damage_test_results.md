# Damage detector: test-split results (YOLO11n, CarDD, 6 classes, boxes)

All numbers below were printed by the evaluation notebook (`ml-services/notebooks/eval_damage.ipynb`,
Ultralytics 8.4.177; training used 8.4.176) and saved in `docs/results/`. Nothing here is estimated by hand.

## Protocol
- Model: `best.pt` of run `damage_v1` (YOLO11n, COCO-pretrained, 640 px, 50 epochs, seed 42). Training stopped at epoch 50 (no early stop).
- Data: CarDD, official split. **Test = 374 images, 785 boxes.** The test split was used once, after training.
- mAP50 and mAP50-95: Ultralytics' official test evaluation (confidence 0.001, NMS IoU 0.7).
- Precision and recall: at a **confidence threshold chosen on the validation split (0.35, best overall F1 on val)**, applied unchanged to the test split. A prediction counts as correct if it has the right class and IoU >= 0.5 with an unmatched ground-truth box.
- Wrong-class matches count as a miss for the true class and a false positive for the predicted class.

## Results (test split)
| Class | Instances | mAP50 | mAP50-95 | Precision @0.35 | Recall @0.35 | TP | FP | FN |
|---|---|---|---|---|---|---|---|---|
| dent | 236 | 0.583 | 0.330 | 0.580 | 0.597 | 141 | 102 | 95 |
| scratch | 307 | 0.573 | 0.318 | 0.575 | 0.547 | 168 | 124 | 139 |
| crack | 70 | 0.335 | 0.188 | 0.447 | 0.300 | 21 | 26 | 49 |
| glass_shatter | 71 | 0.985 | 0.927 | 0.931 | 0.944 | 67 | 5 | 4 |
| lamp_broken | 69 | 0.828 | 0.688 | 0.740 | 0.783 | 54 | 19 | 15 |
| tire_flat | 32 | 0.929 | 0.875 | 0.867 | 0.812 | 26 | 4 | 6 |
| **all** | **785** | **0.706** | **0.555** | **0.630** | **0.608** | 477 | 280 | 308 |

Overall F1 at 0.35 is 0.619 (micro-averaged over all boxes). For comparison, the validation split gave mAP50 0.698 and mAP50-95 0.554 (training log, `best.pt`).

## Reading the results
- Large, distinctive damage is detected well (glass_shatter, tire_flat, lamp_broken). Surface damage is weak: dent and scratch are mediocre, crack is the weakest class.
- The number of training boxes does not explain this: tire_flat has the fewest (225) but scores second best.
- Most errors at IoU 0.5 are misses and false alarms, not wrong-class labels. Dent and scratch are swapped only 6 and 15 times. Misses and false alarms are of similar size for the same classes (dent 89 missed vs 85 false alarms, scratch 122 vs 116), which is consistent with boxes that overlap the right damage but not tightly enough (IoU < 0.5). This is a hypothesis: the confusion matrix cannot separate "nothing detected" from "detected with IoU below 0.5".
- On the eight random examples, correct detections were large, high-contrast damage with confidence 0.75 to 0.93. The errors were small, low-contrast damage (a shallow dent on a white door), dent/scratch overlap on one panel where both damage types are visible, and low-confidence extras (0.40 to 0.49). Eight images are an illustration, not a statistic.

## Limitations (state these in the report and viva)
- **Small test counts per class.** For example tire_flat has 32 boxes and crack 70. A simple 95% binomial (Wilson) interval for recall is about 0.65 to 0.91 for tire_flat and 0.21 to 0.42 for crack. It treats boxes as independent, which is only an approximation because boxes in one image are correlated. Per-class numbers are noisy and should not be over-interpreted.
- Overall recall 0.608 means about four in ten annotated damage boxes are not matched at this threshold. Missed damage will under-estimate repair cost.
- Box area overestimates the damaged area (boxes are looser than masks). The severity heuristic uses box area at training and at inference for consistency.
- Single run, single seed. `cache='ram'` can make training non-deterministic, so the run is not guaranteed bit-for-bit reproducible.
- Photos in the dataset are mostly clear daytime shots. Blurry, dark, heavily angled or reflective photos are not covered by this evaluation, so no performance claim is made for them.

## Files in this folder
`test_map_per_class.csv`, `test_prf_per_class.csv`, `threshold_search_val.csv`, `test_summary.json`, `confusion_matrix_test.png`, `examples_1.png`, `examples_2.png`, and the Ultralytics plots from `test_eval/`.

## Dataset citation and licence
CarDD: Wang, Li and Wu, IEEE Transactions on Intelligent Transportation Systems, 2023. Non-commercial research and education use only. Ultralytics is AGPL-3.0 licensed.
