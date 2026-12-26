import os
BENCH = os.environ.get("BENCH_ROOT", os.path.dirname(os.path.abspath(__file__)))
import os
"""Statistics for zone decisions (feedback items 6-8). Resampling unit = image (cluster).
Usage: python analysis.py <set>   ->  analysis_<set>.json + CSV tables"""
import sys, json, argparse, itertools
import numpy as np, pandas as pd
sys.path.insert(0, BENCH)
from evaluate import MODELS, NAMES, CONDS

ROOT = BENCH
B, NPERM = 2000, 2000
RULES = ["bbox_overlap", "bottom_center", "three_point_any", "three_point_majority", "three_point_all", "bottom_strip"]
RN = {"bbox_overlap": "Bbox-overlap", "bottom_center": "Bottom-centre", "three_point_any": "3-point any",
      "three_point_majority": "3-point >=2", "three_point_all": "3-point all", "bottom_strip": "Bottom strip",
      "pose_strict": "Pose (ankles only)", "pose_fallback": "Pose + 3-point fallback"}
MARGIN_F1 = 0.03


def met(S):
    """S[...,4] = tp, fp, fn, tn  ->  dict of arrays"""
    tp, fp, fn, tn = [S[..., i].astype(float) for i in range(4)]
    P = tp / np.maximum(tp + fp, 1); R = tp / np.maximum(tp + fn, 1)
    return dict(P=P, R=R, F1=2 * P * R / np.maximum(P + R, 1e-12), F2=5 * P * R / np.maximum(4 * P + R, 1e-12),
                FNR=1 - R, FA1000=1000 * fp / np.maximum(fp + tn, 1))


class Data:
    def __init__(self, setname):
        Z = np.load(f"{ROOT}/decisions_{setname}.npz"); self.cl = Z["cluster"]; self.y = Z["y"]
        self.nc = self.cl.max() + 1
        self.pred = {k.replace("__", "|"): Z[k] for k in Z.files if k not in ("cluster", "y")}
        rng = np.random.default_rng(11)
        self.W = np.stack([np.bincount(rng.integers(0, self.nc, self.nc), minlength=self.nc) for _ in range(B)])  # B x nc
        self.perm = rng.integers(0, 2, (NPERM, self.nc)).astype(bool)

    def csum(self, keys):
        """per-cluster tp,fp,fn,tn summed over a list of method keys (pooling configs on the same images)"""
        S = np.zeros((self.nc, 4))
        for k in keys:
            v = self.pred[k]; y = self.y
            for j, m in enumerate([v & y, v & ~y, ~v & y, ~v & ~y]):
                S[:, j] += np.bincount(self.cl, weights=m, minlength=self.nc)
        return S

    def summary(self, keys):
        S = self.csum(keys); pt = met(S.sum(0)); bt = met(self.W @ S)
        return {m: (float(pt[m]), *np.percentile(bt[m], [2.5, 97.5]).tolist()) for m in pt}

    def compare(self, ka, kb, metric="F1"):
        """difference a-b: point, 95% CI, 90% CI (TOST), permutation p"""
        Sa, Sb = self.csum(ka), self.csum(kb)
        d = met(Sa.sum(0))[metric] - met(Sb.sum(0))[metric]
        bd = met(self.W @ Sa)[metric] - met(self.W @ Sb)[metric]
        Pa = np.where(self.perm[..., None], Sb[None], Sa[None]).sum(1); Pb = np.where(self.perm[..., None], Sa[None], Sb[None]).sum(1)
        pd_ = met(Pa)[metric] - met(Pb)[metric]
        p = (1 + np.sum(np.abs(pd_) >= abs(d) - 1e-12)) / (NPERM + 1)
        return dict(d=float(d), lo=float(np.percentile(bd, 2.5)), hi=float(np.percentile(bd, 97.5)),
                    lo90=float(np.percentile(bd, 5)), hi90=float(np.percentile(bd, 95)), p=float(p))


def holm(ps):
    o = np.argsort(ps); adj = np.empty(len(ps)); run = 0
    for i, j in enumerate(o): run = max(run, min(1, (len(ps) - i) * ps[j])); adj[j] = run
    return adj


def main(setname):
    D = Data(setname); out = {}
    K = lambda m, c, r: f"{m}|{c}|{r}"
    allc = lambda r, ms=MODELS, cs=CONDS: [K(m, c, r) for m in ms for c in cs]
    # 1) rules pooled over 7 detectors x 4 conditions, and oracle
    out["rules_pooled"] = {r: D.summary(allc(r)) for r in RULES}
    out["rules_oracle"] = {r: D.summary([f"oracle|-|{r}"]) for r in RULES}
    cmp = {r: D.compare(allc(r), allc("bbox_overlap")) for r in RULES[1:]}
    adj = holm([cmp[r]["p"] for r in cmp])
    for r, a in zip(cmp, adj): cmp[r]["p_holm"] = float(a)
    out["rules_vs_bbox_F1"] = cmp
    out["rules_vs_bbox_F2"] = {r: D.compare(allc(r), allc("bbox_overlap"), "F2") for r in RULES[1:]}
    out["rules_vs_bbox_R"] = {r: D.compare(allc(r), allc("bbox_overlap"), "R") for r in RULES[1:]}
    # per detector x condition: 3-point any vs bbox (28 tests, Holm)
    per = {}
    for m, c in itertools.product(MODELS, CONDS):
        per[f"{m}|{c}"] = D.compare([K(m, c, "three_point_any")], [K(m, c, "bbox_overlap")])
    adj = holm([v["p"] for v in per.values()])
    for (k, v), a in zip(per.items(), adj): v["p_holm"] = float(a)
    out["any_vs_bbox_per_config"] = per
    # 2) detectors: 3-point any, pooled over conditions; vs YOLOv8n with TOST
    det = {m: D.summary(allc("three_point_any", [m])) for m in MODELS}
    dcmp = {m: D.compare(allc("three_point_any", [m]), allc("three_point_any", ["yolov8n"])) for m in MODELS if m != "yolov8n"}
    adj = holm([v["p"] for v in dcmp.values()])
    for (m, v), a in zip(dcmp.items(), adj):
        v["p_holm"] = float(a); v["equivalent"] = bool(v["lo90"] > -MARGIN_F1 and v["hi90"] < MARGIN_F1)
    out["detectors_any"] = det; out["detectors_vs_v8n"] = dcmp
    out["conditions_any"] = {c: D.summary([K(m, c, "three_point_any") for m in MODELS]) for c in CONDS}
    # 3) pose baselines vs box rules on the same backbone family
    pose = {}
    for pm, bm in (("yolo11n-pose", "yolo11n"), ("yolo26n-pose", "yolo26n")):
        if K(pm, "clean", "pose_strict") not in D.pred: continue
        for r in ("pose_strict", "pose_fallback"): pose[f"{pm}|{r}"] = D.summary(allc(r, [pm]))
        for r in ("bbox_overlap", "bottom_center", "three_point_any", "bottom_strip"): pose[f"{bm}|{r}"] = D.summary(allc(r, [bm]))
        for r in ("pose_strict", "pose_fallback"):
            pose[f"{pm}|{r}|vs_any_F1"] = D.compare(allc(r, [pm]), allc("three_point_any", [bm]))
            pose[f"{pm}|{r}|vs_any_F2"] = D.compare(allc(r, [pm]), allc("three_point_any", [bm]), "F2")
    out["pose"] = pose
    # 4) factor model: correctness ~ detector*rule*condition (two-way), cluster-robust by image
    out["factor_model"] = factor_model(D)
    json.dump(out, open(f"{ROOT}/analysis_{setname}.json", "w"), indent=1)
    return out


def factor_model(D):
    import statsmodels.api as sm, statsmodels.formula.api as smf
    rows = []
    for m, c, r in itertools.product(MODELS, CONDS, RULES):
        v = D.pred[f"{m}|{c}|{r}"]; corr = (v == D.y)
        k = np.bincount(D.cl, weights=corr, minlength=D.nc); n = np.bincount(D.cl, minlength=D.nc)
        for i in np.nonzero(n)[0]: rows.append((i, m, c, r, k[i] / n[i], n[i]))
    df = pd.DataFrame(rows, columns=["img", "det", "cond", "rule", "acc", "n"])
    f = "acc ~ C(det) + C(rule) + C(cond) + C(det):C(rule) + C(det):C(cond) + C(rule):C(cond)"
    mod = smf.glm(f, df, family=sm.families.Binomial(), var_weights=df["n"]).fit(cov_type="cluster", cov_kwds={"groups": df["img"]})
    res = {}
    wt = mod.wald_test_terms(skip_single=False, scalar=True)
    tab = wt.table
    for term in tab.index:
        if term == "Intercept": continue
        res[term] = dict(chi2=float(tab.loc[term, "statistic"]), df=int(tab.loc[term, "df_constraint"]), p=float(tab.loc[term, "pvalue"]))
    # share of deviance-like spread: range of marginal mean accuracy per factor
    for fac in ("det", "rule", "cond"):
        g = df.assign(w=df.acc * df.n).groupby(fac)[["w", "n"]].sum(); acc = g.w / g.n
        res[f"range_{fac}"] = float(acc.max() - acc.min())
    return res


if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("set"); a = ap.parse_args()
    o = main(a.set)
    pr = lambda t: f"{t[0]:.3f} [{t[1]:.3f},{t[2]:.3f}]"
    for r, v in o["rules_pooled"].items(): print(f"{RN[r]:16s} P {pr(v['P'])} R {pr(v['R'])} F1 {pr(v['F1'])} F2 {pr(v['F2'])} FA/1000 {v['FA1000'][0]:.0f}")
    for r, v in o["rules_vs_bbox_F1"].items(): print(f"dF1 {RN[r]:16s} {v['d']:+.3f} [{v['lo']:+.3f},{v['hi']:+.3f}] p_holm={v['p_holm']:.4f}")
    print("28 configs any>bbox sig:", sum(v["d"] > 0 and v["p_holm"] < 0.05 for v in o["any_vs_bbox_per_config"].values()),
          "min d", min(v["d"] for v in o["any_vs_bbox_per_config"].values()))
    for m, v in o["detectors_vs_v8n"].items(): print(f"{m:9s} dF1 {v['d']:+.3f} [{v['lo']:+.3f},{v['hi']:+.3f}] 90%[{v['lo90']:+.3f},{v['hi90']:+.3f}] p_holm={v['p_holm']:.3f} equiv={v['equivalent']}")
    for k, v in o["pose"].items(): print(k, {m: round(x[0] if isinstance(x, tuple) or isinstance(x, list) else x, 3) for m, x in v.items()} if "vs" not in k else {kk: round(vv, 4) for kk, vv in v.items()})
    print(json.dumps(o["factor_model"], indent=0))
