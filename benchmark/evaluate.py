import os
BENCH = os.environ.get("BENCH_ROOT", os.path.dirname(os.path.abspath(__file__)))
import json, glob, os
import numpy as np, cv2
from shapely.geometry import Polygon, box as sbox
from scipy import stats

ROOT = BENCH
LBL = f"{ROOT}/data/coco128/labels/train2017"
MODELS = ["yolov5nu", "yolov8n", "yolov9t", "yolov10n", "yolo11n", "yolo12n", "yolo26n"]
NAMES = {"yolov5nu": "YOLOv5n-u", "yolov8n": "YOLOv8n", "yolov9t": "YOLOv9t", "yolov10n": "YOLOv10n",
         "yolo11n": "YOLO11n", "yolo12n": "YOLO12n", "yolo26n": "YOLO26n"}
CONDS = ["clean", "jpeg65", "lowlight", "motionblur"]
THR = np.linspace(0.5, 0.95, 10)
CONF = 0.30


def load_gt(hw_by_img):
    gt = {}
    for k, (h, w) in hw_by_img.items():
        f = f"{LBL}/{k}.txt"
        bx = []
        if os.path.exists(f):
            for line in open(f):
                c, x, y, bw, bh = map(float, line.split()[:5])
                if int(c) == 0:
                    bx.append([(x - bw / 2) * w, (y - bh / 2) * h, (x + bw / 2) * w, (y + bh / 2) * h])
        gt[k] = np.array(bx).reshape(-1, 4)
    return gt


def iou(a, b):
    x1 = np.maximum(a[:, None, 0], b[None, :, 0]); y1 = np.maximum(a[:, None, 1], b[None, :, 1])
    x2 = np.minimum(a[:, None, 2], b[None, :, 2]); y2 = np.minimum(a[:, None, 3], b[None, :, 3])
    inter = np.clip(x2 - x1, 0, None) * np.clip(y2 - y1, 0, None)
    aa = (a[:, 2] - a[:, 0]) * (a[:, 3] - a[:, 1]); bb = (b[:, 2] - b[:, 0]) * (b[:, 3] - b[:, 1])
    return inter / (aa[:, None] + bb[None, :] - inter + 1e-9)


def match_image(pb, pc, gb):
    """returns tp matrix [n_pred, n_thr] (greedy by conf, COCO style)"""
    order = np.argsort(-pc); pb = pb[order]; pc = pc[order]
    tp = np.zeros((len(pb), len(THR)), bool)
    if len(gb) and len(pb):
        ious = iou(pb, gb)
        for t, th in enumerate(THR):
            used = np.zeros(len(gb), bool)
            for i in range(len(pb)):
                cand = np.where((ious[i] >= th) & ~used)[0]
                if len(cand):
                    j = cand[np.argmax(ious[i, cand])]; used[j] = True; tp[i, t] = True
    return pc, tp


def ap_from(conf, tp, npos):
    if npos == 0: return np.zeros(len(THR))
    o = np.argsort(-conf); tp = tp[o]
    aps = []
    for t in range(len(THR)):
        ctp = np.cumsum(tp[:, t]); cfp = np.cumsum(~tp[:, t])
        rec = ctp / npos; prec = ctp / np.maximum(ctp + cfp, 1e-9)
        prec = np.maximum.accumulate(prec[::-1])[::-1] if len(prec) else prec
        rs = np.linspace(0, 1, 101); q = np.zeros(101)
        idx = np.searchsorted(rec, rs, side="left")
        for r, i in enumerate(idx):
            if i < len(prec): q[r] = prec[i]
        aps.append(q.mean())
    return np.array(aps)


def det_metrics(pred, gt, boot=1000, seed=0):
    keys = sorted(gt)
    per = {}
    for k in keys:
        pb = np.array(pred[k]["xyxy"]).reshape(-1, 4); pc = np.array(pred[k]["conf"])
        c, tp = match_image(pb, pc, gt[k]); per[k] = (c, tp, len(gt[k]))

    def agg(ks):
        c = np.concatenate([per[k][0] for k in ks]); tp = np.concatenate([per[k][1] for k in ks])
        n = sum(per[k][2] for k in ks)
        return c, tp, n
    c, tp, n = agg(keys)
    aps = ap_from(c, tp, n)
    m = c >= CONF
    P = tp[m, 0].sum() / max(m.sum(), 1); R = tp[m, 0].sum() / n
    rng = np.random.default_rng(seed); b50 = []
    for _ in range(boot):
        ks = list(rng.choice(keys, len(keys)))
        cc, tt, nn = agg(ks); b50.append(ap_from(cc, tt[:, :1].repeat(len(THR), 1), nn)[0])
    lo, hi = np.percentile(b50, [2.5, 97.5])
    return dict(ap50=aps[0], ap5095=aps.mean(), P=P, R=R, F1=2 * P * R / (P + R + 1e-9),
                ap50_lo=lo, ap50_hi=hi, npos=n)


def make_polygons(h, w, k, rng):
    polys = []
    for _ in range(k):
        cx = rng.uniform(0.2, 0.8) * w; cy = rng.uniform(0.5, 0.85) * h
        hw = rng.uniform(0.12, 0.30) * w; hh = rng.uniform(0.08, 0.18) * h
        skew = rng.uniform(-0.25, 0.25) * hw  # trapezoid: perspective of a road crossing
        pts = [(cx - hw * 0.75 + skew, cy - hh), (cx + hw * 0.75 + skew, cy - hh), (cx + hw, cy + hh), (cx - hw, cy + hh)]
        polys.append(np.array(pts, np.float32))
    return polys


def footpoints(b):
    x1, y1, x2, y2 = b
    return [(x1, y2), (x2, y2), ((x1 + x2) / 2, y2)]


def in_zone_foot(boxes, poly, npts=3):
    for b in boxes:
        pts = footpoints(b) if npts == 3 else [footpoints(b)[2]]
        for p in pts:
            if cv2.pointPolygonTest(poly, (float(p[0]), float(p[1])), False) >= 0:
                return True
    return False


def in_zone_bbox(boxes, poly):
    P = Polygon(poly)
    return any(P.intersection(sbox(*b)).area > 0 for b in boxes)


def zone_eval(pred, gt, hw, k=20, seed=7):
    rng = np.random.default_rng(seed)
    y_true, y = [], {"foot3": [], "foot1": [], "bbox": []}
    for key in sorted(gt):
        h, w = hw[key]
        polys = make_polygons(h, w, k, rng)
        pb = np.array(pred[key]["xyxy"]).reshape(-1, 4); pc = np.array(pred[key]["conf"])
        pb = pb[pc >= CONF]
        for poly in polys:
            y_true.append(in_zone_foot(gt[key], poly))
            y["foot3"].append(in_zone_foot(pb, poly, 3))
            y["foot1"].append(in_zone_foot(pb, poly, 1))
            y["bbox"].append(in_zone_bbox(pb, poly))
    yt = np.array(y_true); out = {"n": len(yt), "pos": int(yt.sum())}
    for mth, v in y.items():
        v = np.array(v); tp = (v & yt).sum(); fp = (v & ~yt).sum(); fn = (~v & yt).sum(); tn = (~v & ~yt).sum()
        P = tp / max(tp + fp, 1); R = tp / max(tp + fn, 1)
        out[mth] = dict(TP=int(tp), FP=int(fp), FN=int(fn), TN=int(tn), P=P, R=R, F1=2 * P * R / (P + R + 1e-9),
                        correct=(v == yt).tolist())
    # McNemar foot3 vs bbox
    a = np.array(out["foot3"]["correct"]); b = np.array(out["bbox"]["correct"])
    n01 = int((a & ~b).sum()); n10 = int((~a & b).sum())
    out["mcnemar"] = dict(foot_only=n01, bbox_only=n10,
                          p=float(stats.binomtest(min(n01, n10), n01 + n10, 0.5).pvalue) if n01 + n10 else 1.0)
    for mth in y: out[mth].pop("correct")
    return out


if __name__ == "__main__":
    first = json.load(open(f"{ROOT}/preds/yolov5nu__clean.json"))
    hw = {k: v["hw"] for k, v in first.items()}
    gt = load_gt(hw)
    # oracle: ground-truth boxes as detector -> isolates the decision rule
    oracle = {k: {"xyxy": gt[k].tolist(), "conf": [1.0] * len(gt[k])} for k in gt}
    R = {"det": {}, "zone": {}, "oracle_zone": zone_eval(oracle, gt, hw)}
    for m in MODELS:
        for c in CONDS:
            f = f"{ROOT}/preds/{m}__{c}.json"
            if not os.path.exists(f): continue
            p = json.load(open(f))
            R["det"][f"{m}|{c}"] = det_metrics(p, gt)
            R["zone"][f"{m}|{c}"] = zone_eval(p, gt, hw)
            d = R["det"][f"{m}|{c}"]; z = R["zone"][f"{m}|{c}"]
            print(f"{m:9s} {c:10s} AP50={d['ap50']:.3f} [{d['ap50_lo']:.3f},{d['ap50_hi']:.3f}] AP={d['ap5095']:.3f} "
                  f"P={d['P']:.3f} R={d['R']:.3f} | zone F1 foot3={z['foot3']['F1']:.3f} bbox={z['bbox']['F1']:.3f} "
                  f"P foot3={z['foot3']['P']:.3f} bbox={z['bbox']['P']:.3f} p={z['mcnemar']['p']:.1e}", flush=True)
    json.dump(R, open(f"{ROOT}/results.json", "w"), indent=1, default=float)
