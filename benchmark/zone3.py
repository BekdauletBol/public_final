"""Per-decision zone predictions for all detectors x conditions x rules, plus pose baselines.
Output: decisions_<set>.npz with cluster ids (image), ground truth and one boolean vector per method."""
import os
BENCH = os.environ.get("BENCH_ROOT", os.path.dirname(os.path.abspath(__file__)))
import sys, os, json, argparse, zipfile
import numpy as np
sys.path.insert(0, f"{BENCH}/../backend"); sys.path.insert(0, os.path.dirname(__file__))
from publicsafe.core.rules import ZonePolygon, ALL_RULES, RuleId
from publicsafe.core.models import Detection
from evaluate import iou, MODELS, CONDS
from zone2 import polys_for

ROOT = BENCH
CONF, KCONF = 0.30, 0.50
POSE = ["yolo11n-pose", "yolo26n-pose"]


def labels(setname, hw):
    """GT person boxes and visible ankles per image."""
    if setname == "coco128":
        det = lambda k: open(f"{ROOT}/data/coco128/labels/train2017/{k}.txt").read() if os.path.exists(f"{ROOT}/data/coco128/labels/train2017/{k}.txt") else ""
        pdir = f"{ROOT}/data/coco-pose/labels/train2017"
    else:
        z = zipfile.ZipFile(f"{ROOT}/data/det.zip"); names = set(z.namelist())
        det = lambda k: z.open(f"coco/labels/val2017/{k}.txt").read().decode() if f"coco/labels/val2017/{k}.txt" in names else ""
        pdir = f"{ROOT}/data/coco-pose/labels/val2017"
    gt, ank = {}, {}
    for k, (h, w) in hw.items():
        bx = []
        for line in det(k).splitlines():
            c, x, y, bw, bh = map(float, line.split()[:5])
            if int(c) == 0: bx.append([(x - bw / 2) * w, (y - bh / 2) * h, (x + bw / 2) * w, (y + bh / 2) * h])
        gt[k] = np.array(bx).reshape(-1, 4); a = [None] * len(bx)
        f = f"{pdir}/{k}.txt"
        if os.path.exists(f) and len(bx):
            rows = [list(map(float, l.split())) for l in open(f)]
            pb = np.array([[(r[1] - r[3] / 2) * w, (r[2] - r[4] / 2) * h, (r[1] + r[3] / 2) * w, (r[2] + r[4] / 2) * h] for r in rows])
            M = iou(gt[k], pb)
            for i in range(len(bx)):
                j = int(np.argmax(M[i]))
                if M[i, j] < 0.7: continue
                kp = np.array(rows[j][5:]).reshape(17, 3)
                pts = [(kp[q, 0] * w, kp[q, 1] * h) for q in (15, 16) if kp[q, 2] > 0]
                if pts: a[i] = pts
        ank[k] = a
    return gt, ank


def cases_for(gt, ank, hw, seed=7):
    rng = np.random.default_rng(seed); cases = []; amb = 0
    for k in sorted(gt):
        h, w = hw[k]
        for pts in polys_for(h, w, rng):
            Z = ZonePolygon(pts, w, h); state = False; unknown = False
            for b, a in zip(gt[k], ank[k]):
                if a is None:
                    if Z.rules_for(Detection(tuple(b), 1.0))[RuleId.BBOX_OVERLAP]: unknown = True
                elif any(Z.covers_point(x, y) for x, y in a): state = True
            if unknown and not state: amb += 1; continue
            cases.append((k, Z, state))
    return cases, amb


def det_decisions(pred, cases):
    out = {r.value: np.zeros(len(cases), bool) for r in ALL_RULES}; cache = {}; viol = 0
    for i, (k, Z, _) in enumerate(cases):
        if k not in cache:
            b = np.array(pred[k]["xyxy"]).reshape(-1, 4); c = np.array(pred[k]["conf"])
            cache[k] = [Detection(tuple(map(float, bb)), float(cc)) for bb, cc in zip(b, c) if cc >= CONF]
        res = [Z.rules_for(d) for d in cache[k]]
        for r in ALL_RULES: out[r.value][i] = any(x[r] for x in res)
        viol += any(x[RuleId.THREE_POINT_ANY] and not x[RuleId.BBOX_OVERLAP] for x in res)
    return out, viol


def pose_decisions(pred, cases):
    strict = np.zeros(len(cases), bool); fb = np.zeros(len(cases), bool); noank = 0; npers = 0
    for i, (k, Z, _) in enumerate(cases):
        e = pred[k]
        for b, kp in zip(e["xyxy"], e["kpt"]):
            conf_pts = [(x, y) for x, y, c in kp if c >= KCONF]
            if conf_pts:
                if any(Z.covers_point(x, y) for x, y in conf_pts): strict[i] = fb[i] = True
            elif Z.rules_for(Detection(tuple(map(float, b)), 1.0))[RuleId.THREE_POINT_ANY]:
                fb[i] = True
    for k in {c[0] for c in cases}:
        for kp in pred[k]["kpt"]:
            npers += 1; noank += not any(c >= KCONF for _, _, c in kp)
    return strict, fb, noank / max(npers, 1)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("set"); a = ap.parse_args()
    P = f"{ROOT}/preds_{a.set}"
    first = json.load(open(f"{P}/yolov8n__clean.json")); hw = {k: v["hw"] for k, v in first.items()}
    gt, ank = labels(a.set, hw); cases, amb = cases_for(gt, ank, hw)
    img_ids = sorted(gt); cl = np.array([img_ids.index(c[0]) for c in cases]); y = np.array([c[2] for c in cases])
    D = {}; meta = dict(images=len(gt), persons=int(sum(len(v) for v in gt.values())),
                        persons_ankle=int(sum(x is not None for v in ank.values() for x in v)),
                        decisions=len(cases), ambiguous=amb, positives=int(y.sum()), nesting_violations={})
    oracle = {k: {"xyxy": gt[k].tolist(), "conf": [1.0] * len(gt[k])} for k in gt}
    o, _ = det_decisions(oracle, cases)
    for r, v in o.items(): D[f"oracle|-|{r}"] = v
    for m in MODELS:
        for c in CONDS:
            dd, viol = det_decisions(json.load(open(f"{P}/{m}__{c}.json")), cases)
            meta["nesting_violations"][f"{m}|{c}"] = int(viol)
            for r, v in dd.items(): D[f"{m}|{c}|{r}"] = v
    meta["pose_no_ankle_frac"] = {}
    for m in POSE:
        for c in CONDS:
            f = f"{P}/{m}__{c}.json"
            if not os.path.exists(f): continue
            s, fb, na = pose_decisions(json.load(open(f)), cases)
            D[f"{m}|{c}|pose_strict"] = s; D[f"{m}|{c}|pose_fallback"] = fb; meta["pose_no_ankle_frac"][f"{m}|{c}"] = na
    np.savez_compressed(f"{ROOT}/decisions_{a.set}.npz", cluster=cl, y=y, **{k.replace("|", "__"): v for k, v in D.items()})
    json.dump(meta, open(f"{ROOT}/decisions_{a.set}_meta.json", "w"), indent=1)
    print(json.dumps({k: v for k, v in meta.items() if k != "nesting_violations"}, indent=1),
          "nesting violations total:", sum(meta["nesting_violations"].values()))
