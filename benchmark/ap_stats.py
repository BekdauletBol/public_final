"""Person AP per detector x condition with image-level (cluster) bootstrap CIs, paired differences vs YOLOv8n,
TOST equivalence (margin 0.02 AP@[.5:.95], fixed in PROTOCOL_v2), Holm-corrected paired permutation-free bootstrap p.
Usage: python ap_stats.py <set>"""
import os
BENCH = os.environ.get("BENCH_ROOT", os.path.dirname(os.path.abspath(__file__)))
import sys, json, os
import numpy as np
sys.path.insert(0, BENCH)
from evaluate import match_image, ap_from, MODELS, CONDS
from zone3 import labels

ROOT = BENCH; B = 1000; MARGIN = 0.02; CONF = 0.30
setname = sys.argv[1]
P = f"{ROOT}/preds_{setname}"
first = json.load(open(f"{P}/yolov8n__clean.json")); hw = {k: v["hw"] for k, v in first.items()}
gt, _ = labels(setname, hw); keys = sorted(gt)
rng = np.random.default_rng(3); idx = [rng.integers(0, len(keys), len(keys)) for _ in range(B)]


def per(m, c):
    p = json.load(open(f"{P}/{m}__{c}.json")); out = []
    for k in keys:
        pb = np.array(p[k]["xyxy"]).reshape(-1, 4); pc = np.array(p[k]["conf"])
        cc, tp = match_image(pb, pc, gt[k]); out.append((cc, tp, len(gt[k])))
    return out


def ap(d, ii):
    c = np.concatenate([d[i][0] for i in ii]); t = np.concatenate([d[i][1] for i in ii]); n = sum(d[i][2] for i in ii)
    a = ap_from(c, t, n); return a.mean(), a[0]


def pr(d):
    c = np.concatenate([x[0] for x in d]); t = np.concatenate([x[1] for x in d]); n = sum(x[2] for x in d)
    m = c >= CONF; return t[m, 0].sum() / max(m.sum(), 1), t[m, 0].sum() / n


allk = np.arange(len(keys)); R = {"npersons": int(sum(len(v) for v in gt.values())), "nimages": len(keys)}
for c in CONDS:
    base = per("yolov8n", c); bb = np.array([ap(base, i)[0] for i in idx])
    for m in MODELS:
        d = base if m == "yolov8n" else per(m, c)
        a, a50 = ap(d, allk); bs = bb if m == "yolov8n" else np.array([ap(d, i)[0] for i in idx])
        Pp, Rr = pr(d)
        e = dict(ap=a, ap50=a50, lo=float(np.percentile(bs, 2.5)), hi=float(np.percentile(bs, 97.5)), P=float(Pp), R=float(Rr))
        if m != "yolov8n":
            diff = bs - bb; dd = a - ap(base, allk)[0]
            e.update(d=float(dd), dlo=float(np.percentile(diff, 2.5)), dhi=float(np.percentile(diff, 97.5)),
                     dlo90=float(np.percentile(diff, 5)), dhi90=float(np.percentile(diff, 95)),
                     p=float(min(1, 2 * min((diff <= 0).mean(), (diff >= 0).mean()))))
            e["equivalent"] = bool(e["dlo90"] > -MARGIN and e["dhi90"] < MARGIN)
        R[f"{m}|{c}"] = e
        print(f"{c:10s} {m:9s} AP={a:.3f} [{e['lo']:.3f},{e['hi']:.3f}] AP50={a50:.3f} P={Pp:.2f} R={Rr:.2f}" +
              (f"  d={e['d']:+.3f} [{e['dlo']:+.3f},{e['dhi']:+.3f}] eq={e['equivalent']}" if m != "yolov8n" else ""), flush=True)
# Holm over the 24 detector-vs-v8n comparisons
ks = [k for k in R if isinstance(R[k], dict) and "p" in R[k]]; ps = np.array([R[k]["p"] for k in ks]); o = np.argsort(ps); run = 0
for i, j in enumerate(o): run = max(run, min(1, (len(ps) - i) * ps[j])); R[ks[j]]["p_holm"] = float(run)
json.dump(R, open(f"{ROOT}/ap_{setname}.json", "w"), indent=1, default=float)
