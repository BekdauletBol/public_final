import json, numpy as np, itertools
from scipy import stats
from analysis import Data, holm, CONDS, MODELS
D = Data("val600"); K = lambda m, c, r: f"{m}|{c}|{r}"
out = {}
# pose (26n-pose fallback / strict) vs bbox & bottom strip on YOLO26n: F1, F2, FNR, FA1000
for pr in ("pose_fallback", "pose_strict"):
    for base in ("bbox_overlap", "bottom_strip", "three_point_any"):
        for met in ("F1", "F2", "R"):
            out[f"{pr}_vs_{base}_{met}"] = D.compare([K("yolo26n-pose", c, pr) for c in CONDS], [K("yolo26n", c, base) for c in CONDS], met)
for k, v in out.items(): print(k, {a: round(b, 4) for a, b in v.items()})
# per-condition (YOLO26n) for key methods
pc = {}
for c in CONDS:
    for name, key in (("bbox", K("yolo26n", c, "bbox_overlap")), ("any", K("yolo26n", c, "three_point_any")),
                      ("strip", K("yolo26n", c, "bottom_strip")), ("pose_fb", K("yolo26n-pose", c, "pose_fallback"))):
        s = D.summary([key]); pc[f"{c}|{name}"] = s
        print(c, name, " ".join(f"{m}={s[m][0]:.3f}" for m in ("P", "R", "F1", "F2", "FA1000")))
# latency stats
L = json.load(open("latency_val600.json")); M = [m for m in L if not m.startswith("_")]
lat = {m: np.array(L[m]["lat_ms"]) for m in M}
kw = stats.kruskal(*lat.values()); print("KW", kw)
pv = {m: stats.mannwhitneyu(lat[m], lat["yolov8n"]).pvalue for m in M if m != "yolov8n"}
adj = dict(zip(pv, holm(list(pv.values()))))
latsum = {m: dict(med=float(np.median(lat[m])), p95=float(np.percentile(lat[m], 95)), sd=float(lat[m].std()),
                  params=L[m]["params"], gflops=L[m]["gflops"], p_holm=float(adj.get(m, np.nan))) for m in M}
for m, v in latsum.items(): print(m, {a: round(b, 4) if isinstance(b, float) else b for a, b in v.items()})
json.dump(dict(pose_cmp=out, per_cond=pc, lat=latsum, kw=dict(H=float(kw.statistic), p=float(kw.pvalue)), cpu=L["_meta"]),
          open("extra_val600.json", "w"), indent=1)
