"""Table IV, paired differences vs Bbox-overlap (and pose vs anchor rules) under each ground-truth definition.
Image-cluster bootstrap, 2,000 resamples. Post hoc. Reuses the ground-truth builders of sens.py."""
import json, sys, os
import numpy as np
src = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "sens.py")).read().split("\nOUT = {}")[0]
exec(compile(src, "sens.py", "exec"))
B = 2000; PK = "pose_fallback"


def per_image(cases):
    y = np.array([c[2] for c in cases]); img = np.array([keys.index(c[0]) for c in cases]); n = len(keys)
    T = {}
    def add(name, v):
        t = T.setdefault(name, np.zeros((n, 3)))
        for j, q in enumerate((v & y, v & ~y, ~v & y)): t[:, j] += np.bincount(img, q, n)
    for c in CONDS:
        for m in MODELS:
            d, _ = det_decisions(json.load(open(f"{P}/{m}__{c}.json")), cases)
            for r in RULES:
                add(r, d[r])
                if m == "yolo26n": add(r + "@26n", d[r])
        _, fb, _ = pose_decisions(json.load(open(f"{P}/yolo26n-pose__{c}.json")), cases); add(PK, fb)
    return T


f1 = lambda s: 2 * s[..., 0] / (2 * s[..., 0] + s[..., 1] + s[..., 2])
OUT = {}
for name, pts, mode in (("ankle_drop", ank, "drop"), ("ankle_amb_empty", ank, "empty"), ("ankle_amb_occupied", ank, "occupied"), ("mask_drop", foot, "drop")):
    cases, _ = build(pts, mode); T = per_image(cases)
    w = np.random.default_rng(2027).multinomial(len(keys), np.ones(len(keys)) / len(keys), size=B).astype(float)
    F = {k: (float(f1(t.sum(0))), f1(w @ t)) for k, t in T.items()}
    def diff(a, b):
        d = F[a][1] - F[b][1]; return dict(d=F[a][0] - F[b][0], lo=float(np.percentile(d, 2.5)), hi=float(np.percentile(d, 97.5)))
    OUT[name] = dict(F1={k: v[0] for k, v in F.items()},
                     vs_bbox={r: diff(r, "bbox_overlap") for r in RULES[1:]},
                     pose_vs={r: diff(PK, r + "@26n") for r in RULES})
    print(name)
    for g in ("vs_bbox", "pose_vs"):
        for r, v in OUT[name][g].items(): print(f"   {g:8s} {r:22s} {v['d']:+.3f} [{v['lo']:+.3f}, {v['hi']:+.3f}]")
json.dump(OUT, open(f"{BENCH}/results/sens_boot_val600.json", "w"), indent=1)
