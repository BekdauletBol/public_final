"""Sensitivity analyses for the revision (val600):
A) ambiguous decisions scored once as occupied and once as empty;
B) independent ground-contact label: lowest points of the COCO person segmentation mask;
C) YOLOv8n recall by COCO object size (clean frames, conf 0.30)."""
import os
BENCH = os.environ.get("BENCH_ROOT", os.path.dirname(os.path.abspath(__file__)))
import sys, os, json
import numpy as np
sys.path.insert(0, f"{BENCH}/../backend"); sys.path.insert(0, BENCH)
from publicsafe.core.rules import ZonePolygon, RuleId
from publicsafe.core.models import Detection
from evaluate import iou, match_image, MODELS, CONDS
from zone2 import polys_for
from zone3 import labels, det_decisions, pose_decisions
from analysis import met

ROOT = BENCH; P = f"{ROOT}/preds_val600"
first = json.load(open(f"{P}/yolov8n__clean.json")); hw = {k: v["hw"] for k, v in first.items()}
gt, ank = labels("val600", hw); keys = sorted(gt)

# lowest mask points per GT person (None if unknown: no mask match or person cut by the bottom image edge)
foot = {}
for k in keys:
    h, w = hw[k]; f = f"{ROOT}/data/segval/{k}.txt"; out = [None] * len(gt[k])
    if os.path.exists(f) and len(gt[k]):
        polys = []
        for line in open(f):
            v = line.split()
            if int(v[0]) != 0: continue
            xy = np.array(list(map(float, v[1:]))).reshape(-1, 2) * [w, h]; polys.append(xy)
        if polys:
            pb = np.array([[p[:, 0].min(), p[:, 1].min(), p[:, 0].max(), p[:, 1].max()] for p in polys])
            M = iou(gt[k], pb)
            for i in range(len(gt[k])):
                j = int(np.argmax(M[i]))
                if M[i, j] < 0.7: continue
                p = polys[j]; ymax = p[:, 1].max(); bh = p[:, 1].max() - p[:, 1].min()
                if ymax >= 0.98 * h: continue  # feet likely outside the frame
                out[i] = [tuple(q) for q in p[p[:, 1] >= ymax - 0.02 * bh]]
    foot[k] = out


def build(points, amb_mode):
    """amb_mode: 'drop' | 'occupied' | 'empty'"""
    rng = np.random.default_rng(7); cases = []; amb = 0
    for k in keys:
        h, w = hw[k]
        for pts in polys_for(h, w, rng):
            Z = ZonePolygon(pts, w, h); state = False; unknown = False
            for b, a in zip(gt[k], points[k]):
                if a is None:
                    if Z.rules_for(Detection(tuple(b), 1.0))[RuleId.BBOX_OVERLAP]: unknown = True
                elif any(Z.covers_point(x, y) for x, y in a): state = True
            if unknown and not state:
                amb += 1
                if amb_mode == "drop": continue
                state = amb_mode == "occupied"
            cases.append((k, Z, state))
    return cases, amb


RULES = ["bbox_overlap", "bottom_center", "three_point_any", "three_point_majority", "three_point_all", "bottom_strip"]


def evaluate(cases):
    y = np.array([c[2] for c in cases]); res = {}
    acc = {r: np.zeros(4) for r in RULES}
    for m in MODELS:
        for c in CONDS:
            d, _ = det_decisions(json.load(open(f"{P}/{m}__{c}.json")), cases)
            for r in RULES:
                v = d[r]; acc[r] += [(v & y).sum(), (v & ~y).sum(), (~v & y).sum(), (~v & ~y).sum()]
    for r in RULES: res[r] = {k: float(v) for k, v in met(acc[r]).items()}
    S = np.zeros(4)
    for c in CONDS:
        _, fb, _ = pose_decisions(json.load(open(f"{P}/yolo26n-pose__{c}.json")), cases)
        S += [(fb & y).sum(), (fb & ~y).sum(), (~fb & y).sum(), (~fb & ~y).sum()]
    res["pose_fallback(yolo26n-pose)"] = {k: float(v) for k, v in met(S).items()}
    return res, int(y.sum()), len(y)


OUT = {}
for name, pts, mode in (("ankle_drop", ank, "drop"), ("ankle_amb_occupied", ank, "occupied"), ("ankle_amb_empty", ank, "empty"),
                        ("mask_drop", foot, "drop")):
    cases, amb = build(pts, mode); r, pos, n = evaluate(cases)
    OUT[name] = dict(n=n, pos=pos, amb=amb, rules=r)
    rank = sorted(r, key=lambda k: -r[k]["F1"])
    print(f"{name}: n={n} pos={pos} amb={amb}")
    for k in rank: print(f"   {k:30s} P={r[k]['P']:.3f} R={r[k]['R']:.3f} F1={r[k]['F1']:.3f} F2={r[k]['F2']:.3f} FA={r[k]['FA1000']:.0f}")
# agreement ankle-GT vs mask-GT on zones where both are defined
ca, _ = build(ank, "drop"); cm, _ = build(foot, "drop")
ka = {(c[0], tuple(map(tuple, np.round(c[1].polygon.exterior.coords, 2)))): c[2] for c in ca}
km = {(c[0], tuple(map(tuple, np.round(c[1].polygon.exterior.coords, 2)))): c[2] for c in cm}
common = [k for k in ka if k in km]; a = np.array([ka[k] for k in common]); b = np.array([km[k] for k in common])
po = (a == b).mean(); pe = a.mean() * b.mean() + (1 - a.mean()) * (1 - b.mean()); kappa = (po - pe) / (1 - pe)
OUT["agreement"] = dict(common=len(common), agree=float(po), kappa=float(kappa))
print("agreement", OUT["agreement"])
# C) recall by size, YOLOv8n clean, conf 0.30
p = json.load(open(f"{P}/yolov8n__clean.json")); tot = {"small": [0, 0], "medium": [0, 0], "large": [0, 0]}
for k in keys:
    g = gt[k]
    if not len(g): continue
    pb = np.array(p[k]["xyxy"]).reshape(-1, 4); pc = np.array(p[k]["conf"]); pb = pb[pc >= 0.30]
    hit = np.zeros(len(g), bool)
    if len(pb):
        M = iou(g, pb); used = set()
        for i in np.argsort(-M.max(1)):
            j = int(np.argmax(M[i]))
            if M[i, j] >= 0.5 and j not in used: hit[i] = True; used.add(j)
    area = (g[:, 2] - g[:, 0]) * (g[:, 3] - g[:, 1])
    for a_, hh in zip(area, hit):
        s = "small" if a_ < 32 ** 2 else "medium" if a_ < 96 ** 2 else "large"; tot[s][0] += hh; tot[s][1] += 1
OUT["recall_by_size_v8n_clean"] = {s: dict(n=v[1], recall=v[0] / v[1]) for s, v in tot.items()}
print(OUT["recall_by_size_v8n_clean"])
json.dump(OUT, open(f"{ROOT}/sens_val600.json", "w"), indent=1)
