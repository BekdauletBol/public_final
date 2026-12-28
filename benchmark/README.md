# Benchmark: lightweight YOLO detectors and zone rules (JAIT manuscript)

This folder holds everything behind the manuscript
*Benchmarking Lightweight YOLO Detectors and Zone Decision Rules for Pedestrian Danger-Zone Warnings*: scripts, the evaluation protocol, the image
selection, model checksums, per-decision outputs and the figures.

## What was run

| Paper item | Script | Output in `results/` |
|---|---|---|
| Table I (person AP, CPU latency) | `predict.py`, `ap_stats.py`, `lat_all.py` | `ap_val600.json`, `latency_val600.json` |
| Table II (zone F1 by detector and rule, equivalence vs YOLOv8n) | `zone3.py`, `extra2.py` | `extra2_val600.json` |
| Table III (zone decisions by rule, pose baselines) | `zone3.py`, `analysis.py`, `extra_val.py` | `analysis_val600.json`, `extra_val600.json` |
| Table IV (sensitivity to the ground-truth definition) | `sens.py`, `sens_boot.py` | `sens_val600.json`, `sens_boot_val600.json` |
| Table V, Fig. 4 (scheduling, FIFO vs mailbox) | `scal2.py`, `scal2_summary.py`, `fig_scal2.py` | `scal2_60.json`, `scal2_120.json`, `scal2_summary.json` |
| Condition effects on zone decisions | `extra2.py` | `extra2_val600.json` |
| Fig. 3 | `figs3.py` | `figures/F3v2_results.png` |
| Pilot (COCO128, not independent) | `run_bench.py`, `zone3.py coco128`, `analysis.py coco128` | `results.json`, `analysis_coco128.json` |

`results/decisions_val600.npz` stores, for every one of the 10,102 zone decisions, the image
(cluster id), the ankle ground truth and the boolean output of every detector x condition x rule
and of the pose baselines, so every zone-level table can be recomputed without running a model.

## Reproducing

Environment used: Python 3.13, Ultralytics 8.4.220, PyTorch 2.15.0 (CPU, 2 threads),
OpenCV 5.0.0, Shapely 2.2.0, SciPy 1.18.1, statsmodels 0.15.0, NumPy 2.5.3.
Model checksums: `weights_sha256.txt`.

```bash
cd benchmark
pip install ultralytics shapely scipy statsmodels pandas
mkdir -p w data
# weights (Ultralytics GitHub release assets) -> w/<name>.pt; check against weights_sha256.txt
# labels: coco2017labels.zip, coco2017labels-pose.zip, coco2017labels-segments.zip (Ultralytics assets) -> data/
bash download_val600.sh                      # the 600 val2017 images listed in val_selection.json -> val2017/
mv val2017 data/val2017
python predict.py val600 build && python predict.py val600 det && python predict.py val600 pose
python zone3.py val600 && python analysis.py val600 && python ap_stats.py val600
python extra_val.py && python extra2.py && python sens.py && python sens_boot.py && python lat_all.py
python scal2.py --fps 5 --dur 60 --reps 3 --cams 1,3,5 --out results/scal2_60.json
python scal2.py --fps 5 --dur 120 --reps 2 --cams 3,5 --strategies fifo --out results/scal2_120.json
python scal2_summary.py && python figs3.py && python fig_scal2.py
```

`BENCH_ROOT` overrides the working folder (default: this folder). The rule code is imported
unmodified from `../backend/publicsafe/core/rules.py`.

## About the protocol

`PROTOCOL_v2.md` was written on 2026-12-07, before any prediction on val2017 was computed.
It was **not** registered publicly, so the order of events cannot be verified from outside;
the manuscript says so. Two analyses deviated from it (factor model with cluster-robust GLM
instead of exchangeable GEE; 1,000 instead of 2,000 resamples for AP differences); both are
listed at the end of the protocol. The following were
added after the main results were known and are reported as post hoc: the segmentation-mask
ground truth and the ambiguous-decision scenarios (`sens.py`, `sens_boot.py`), the equivalence tests for
Bbox-overlap and Bottom strip and the condition contrasts (`extra2.py`), and the rationale
for the equivalence margins.

## Field protocol

`PROTOCOL_field_RU.md` (in Russian) describes the planned real-video and phone experiments.
They have not been carried out yet.

## Latency checks added in v1.0.1

| Check | Script | Result |
| --- | --- | --- |
| 9 models, random order, six blocks (Section V-A) | `lat_interleaved.py` | `results/latency_interleaved.json` |
| YOLOv8n on varied photos vs. the two replayed frames (Section V-D) | `lat_session_check.py` | `results/latency_session_check.json` |
