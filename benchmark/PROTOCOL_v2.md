# Evaluation protocol v2 (fixed before running the independent test set)

Date fixed: 2026-12-07. Written before any prediction on COCO val2017 was computed.
Changes after this date are listed at the bottom with a reason.

## 1. Data
- **Pilot (exploratory, reported as such):** COCO128 (128 images of COCO train2017). Not an independent test.
- **Independent test:** COCO val2017 images. None of the evaluated Ultralytics weights was trained on val2017; Ultralytics uses val2017 for validation/model selection during training, which is stated as a limitation.
  - Positive pool: val2017 images with at least one person who has at least one visible ankle keypoint (v > 0) in COCO person_keypoints labels (Ultralytics `coco2017labels-pose.zip`): 1,536 images.
  - Negative pool: val2017 images with no person annotation: 2,307 images.
  - Sample: 500 positive + 100 negative images, `numpy.random.default_rng(2027)`, without replacement (`val_selection.json`).
- Ground-truth person boxes: Ultralytics `coco2017labels.zip` (class 0). Ankle keypoints matched to boxes by IoU >= 0.7.

## 2. Image conditions (identical for every model)
clean; JPEG q=65; low light (gamma 1.8, gain 0.35, Gaussian noise sigma 0.03, then JPEG q=65); motion blur (9-px line kernel, random angle, then JPEG q=65). Seed 42.

## 3. Zones and ground truth
20 random trapezoids per image (seed 7; centre x in [0.2,0.8]W, y in [0.5,0.85]H, half-width [0.12,0.30]W, half-height [0.08,0.18]H, skew +-0.25).
A zone is occupied if a visible ankle of an annotated person lies in it (boundary included). A decision is excluded (ambiguous) if an annotated person without visible ankles overlaps the zone with positive area and no other person makes it occupied.

## 4. Methods
- Detectors: YOLOv5n-u, YOLOv8n, YOLOv9t, YOLOv10n, YOLO11n, YOLO12n, YOLO26n (Ultralytics 8.4.220, SHA-256 in `weights_sha256.txt`), 640 px, person class, confidence 0.30 (deployed default, not tuned).
- Rules: the six rules of `backend/publicsafe/core/rules.py` (unmodified).
- Pose baselines: YOLO11n-pose and YOLO26n-pose, confidence 0.30, keypoint confidence 0.50 (fixed a priori). *Pose-strict*: in zone iff a confident predicted ankle lies in the zone. *Pose+fallback*: a person without a confident ankle falls back to 3-point any on its box.

## 5. Endpoints
Primary: zone-level F1, F2, recall, false-negative rate (FNR), false alarms per 1,000 empty-zone decisions. Secondary: person AP@[.5:.95], AP@0.5, CPU latency.

## 6. Statistics
- Unit of resampling: image (all 20 zones of an image form one cluster).
- 95% CIs: cluster bootstrap over images, 2,000 resamples.
- Paired tests: cluster permutation test (swap the two methods' decisions for whole images), 2,000 permutations; Holm correction within each family (rules vs Bbox-overlap; detectors vs YOLOv8n).
- Factor analysis: GEE logistic regression of decision correctness on Detector, Rule, Condition and their two-way interactions, clustered by image, exchangeable working correlation.
- Equivalence (TOST via 90% cluster-bootstrap CI): margins fixed now: |dAP@[.5:.95]| < 0.02, |d zone F1| < 0.03. "No significant difference" is never reported as equality unless the equivalence test passes.

## 7. What is NOT done here (needs the authors)
Real outdoor video, phone-based scalability, prototype annotation logs (annotators, kappa), event-level metrics on real entries.

## Changes after fixing
Recorded on 2026-12-26 (both deviations were made when the analysis was run on 2026-12-07, but were not written down here at the time):
- Factor model (section 6): fitted as a binomial GLM with image-clustered robust standard errors (`analysis.py`, `factor_model`), i.e. an independence working correlation, instead of GEE with an exchangeable working correlation.
- Box-level AP differences against YOLOv8n: paired image bootstrap with 1,000 resamples (`ap_stats.py`), not 2,000.

Added after the main results were known (post hoc, reported as such in the manuscript): segmentation-mask ground truth and ambiguous-decision scenarios (`sens.py`, `sens_boot.py`); equivalence tests for Bbox-overlap and Bottom strip and the image-condition contrasts (`extra2.py`); the rationale for the equivalence margins. The scheduling experiment (`scal2.py`) is outside this protocol.

Added on 2026-12-28 (post hoc): interleaved latency repeat on COCO128 (`lat_interleaved.py`) and a same-session check of the scheduling frames (`lat_session_check.py`). Both the original latency benchmark and the scheduling runs reported an Intel Xeon at 2.10 GHz (`_meta` / `meta` in the result files); the 2.3 GHz given in earlier manuscript versions was an error.
