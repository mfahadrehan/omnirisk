# OmniRisk progress log

- Day 3, damage detector: YOLO11n fine-tuned on CarDD (6 classes, boxes), 50 epochs on a Colab T4. TEST split (374 images): mAP50 0.706, mAP50-95 0.555. At confidence 0.35 (chosen on validation): overall precision 0.630, recall 0.608. Strong on glass_shatter, tire_flat and lamp_broken; weak on crack (mAP50-95 0.188). Details and limitations: `docs/results/damage_test_results.md`.
