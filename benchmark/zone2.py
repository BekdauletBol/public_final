"""Zone-level evaluation using the public.safe rule implementation (backend/publicsafe/core/rules.py)
and an independent ground truth: COCO ankle keypoints of annotated persons."""
import os
BENCH = os.environ.get("BENCH_ROOT", os.path.dirname(os.path.abspath(__file__)))
import sys, json, os
import numpy as np
from scipy import stats
sys.path.insert(0, f"{BENCH}/../backend")
from publicsafe.core.rules import ZonePolygon, ALL_RULES, RuleId
from publicsafe.core.models import Detection
from evaluate import load_gt, iou, MODELS, CONDS

ROOT = BENCH
POSE = f"{ROOT}/data/coco-pose/labels/train2017"
K, CONF = 20, 0.30


def load_ankles(hw, gt):
    """For every GT person box: list of visible ankle points (px) or None if unknown."""
    out = {}
    for k, boxes in gt.items():
        h, w = hw[k]; ank = [None] * len(boxes)
        f = f"{POSE}/{k}.txt"
        if os.path.exists(f) and len(boxes):
            rows = [list(map(float, l.split())) for l in open(f)]
            pb = np.array([[(r[1] - r[3] / 2) * w, (r[2] - r[4] / 2) * h, (r[1] + r[3] / 2) * w, (r[2] + r[4] / 2) * h] for r in rows])
            M = iou(boxes, pb)
            for i in range(len(boxes)):
                j = int(np.argmax(M[i]))
                if M[i, j] < 0.7: continue
                kp = np.array(rows[j][5:]).reshape(17, 3)
                pts = [(kp[a, 0] * w, kp[a, 1] * h) for a in (15, 16) if kp[a, 2] > 0]
                if pts: ank[i] = pts
        out[k] = ank
    return out


def polys_for(h, w, rng):
    P = []
    for _ in range(K):
        cx = rng.uniform(0.2, 0.8); cy = rng.uniform(0.5, 0.85)
        hw_ = rng.uniform(0.12, 0.30); hh = rng.uniform(0.08, 0.18); sk = rng.uniform(-0.25, 0.25) * hw_
        P.append([(cx - hw_ * .75 + sk, cy - hh), (cx + hw_ * .75 + sk, cy - hh), (cx + hw_, cy + hh), (cx - hw_, cy + hh)])
    return P


def build_cases(hw, gt, ank, seed=7):
    """Returns list of (img, ZonePolygon, gt_state) with ambiguous decisions removed."""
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


def evaluate(pred, cases):
    yt = np.array([c[2] for c in cases]); out = {}
    cache = {}
    for k, Z, _ in cases:
        pass
    ys = {r: [] for r in ALL_RULES}
    for k, Z, _ in cases:
        if k not in cache:
            b = np.array(pred[k]["xyxy"]).reshape(-1, 4); c = np.array(pred[k]["conf"])
            cache[k] = [Detection(tuple(map(float, bb)), float(cc)) for bb, cc in zip(b, c) if cc >= CONF]
        res = [Z.rules_for(d) for d in cache[k]]
        for r in ALL_RULES: ys[r].append(any(x[r] for x in res))
    imgs = np.array([c[0] for c in cases]); uimg = np.unique(imgs)
    rng = np.random.default_rng(0); boot = [np.isin(imgs, rng.choice(uimg, len(uimg))) for _ in range(0)]
    for r in ALL_RULES:
        v = np.array(ys[r]); tp = int((v & yt).sum()); fp = int((v & ~yt).sum()); fn = int((~v & yt).sum())
        P = tp / max(tp + fp, 1); R = tp / max(tp + fn, 1)
        out[r.value] = dict(TP=tp, FP=fp, FN=fn, TN=int((~v & ~yt).sum()), P=P, R=R, F1=2 * P * R / max(P + R, 1e-9))
        out[r.value]["_v"] = v
    bb = out["bbox_overlap"]["_v"] == yt
    for r in ALL_RULES:
        a = out[r.value].pop("_v") == yt
        n01 = int((a & ~bb).sum()); n10 = int((~a & bb).sum())
        out[r.value]["mcnemar_p"] = float(stats.binomtest(min(n01, n10), n01 + n10, .5).pvalue) if n01 + n10 else 1.0
        out[r.value]["better"] = n01; out[r.value]["worse"] = n10
    return out


if __name__ == "__main__":
    first = json.load(open(f"{ROOT}/preds/yolov8n__clean.json")); hw = {k: v["hw"] for k, v in first.items()}
    gt = load_gt(hw); ank = load_ankles(hw, gt)
    nper = sum(len(v) for v in gt.values()); nk = sum(a is not None for v in ank.values() for a in v)
    cases, amb = build_cases(hw, gt, ank)
    print(f"persons {nper}, with visible ankles {nk}; decisions {len(cases)} (+{amb} ambiguous dropped), positives {sum(c[2] for c in cases)}")
    R = {"meta": dict(persons=nper, ankles=nk, n=len(cases), amb=amb, pos=int(sum(c[2] for c in cases)))}
    oracle = {k: {"xyxy": gt[k].tolist(), "conf": [1.0] * len(gt[k])} for k in gt}
    R["oracle"] = evaluate(oracle, cases)
    print("oracle", {r: round(v["F1"], 3) for r, v in R["oracle"].items()})
    for m in MODELS:
        for c in CONDS:
            p = json.load(open(f"{ROOT}/preds/{m}__{c}.json"))
            R[f"{m}|{c}"] = evaluate(p, cases)
            e = R[f"{m}|{c}"]
            print(f"{m:9s} {c:10s} " + " ".join(f"{r[:12]}={v['F1']:.3f}/{v['P']:.2f}" for r, v in e.items()), flush=True)
    json.dump(R, open(f"{ROOT}/zone2.json", "w"), indent=1)
