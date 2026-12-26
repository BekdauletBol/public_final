"""Round-2 statistics (val600): detector x rule F1 with TOST vs YOLOv8n; condition effects on zone decisions."""
import json, numpy as np
from analysis import Data, holm, MODELS, CONDS
D = Data("val600"); K = lambda m, c, r: f"{m}|{c}|{r}"
RULES = ["bbox_overlap", "three_point_any", "bottom_strip"]
out = {"det_rule": {}, "cond": {}}
# 1) F1 per detector x rule pooled over conditions; difference vs YOLOv8n with 90% CI (TOST, margin 0.03)
for r in RULES:
    pv = []
    for m in MODELS:
        s = D.summary([K(m, c, r) for c in CONDS])
        e = {"F1": s["F1"]}
        if m != "yolov8n":
            cmp = D.compare([K(m, c, r) for c in CONDS], [K("yolov8n", c, r) for c in CONDS])
            e.update(cmp); e["equivalent"] = bool(cmp["lo90"] > -0.03 and cmp["hi90"] < 0.03); pv.append((m, cmp["p"]))
        out["det_rule"][f"{m}|{r}"] = e
    adj = holm([p for _, p in pv])
    for (m, _), a in zip(pv, adj): out["det_rule"][f"{m}|{r}"]["p_holm"] = float(a)
for m in MODELS:
    print(f"{m:9s} " + "  ".join(f"{r[:6]} {out['det_rule'][f'{m}|{r}']['F1'][0]:.3f}" + ("" if m == "yolov8n" else f" d{out['det_rule'][f'{m}|{r}']['d']:+.3f}[{out['det_rule'][f'{m}|{r}']['lo90']:+.3f},{out['det_rule'][f'{m}|{r}']['hi90']:+.3f}]{'E' if out['det_rule'][f'{m}|{r}']['equivalent'] else ' '}") for r in RULES))
# 2) zone metrics by condition, pooled over the 7 detectors (box rules) or per pose model
for r in RULES + ["bottom_center"]:
    for c in CONDS:
        out["cond"][f"{r}|{c}"] = D.summary([K(m, c, r) for m in MODELS])
    for c in ("lowlight", "motionblur"):
        out["cond"][f"{r}|clean_vs_{c}"] = D.compare([K(m, c, r) for m in MODELS], [K(m, "clean", r) for m in MODELS])
        out["cond"][f"{r}|clean_vs_{c}_R"] = D.compare([K(m, c, r) for m in MODELS], [K(m, "clean", r) for m in MODELS], "R")
for c in CONDS: out["cond"][f"pose_fallback|{c}"] = D.summary([K("yolo26n-pose", c, "pose_fallback")])
for c in ("lowlight", "motionblur"):
    out["cond"][f"pose_fallback|clean_vs_{c}"] = D.compare([K("yolo26n-pose", c, "pose_fallback")], [K("yolo26n-pose", "clean", "pose_fallback")])
for r in RULES + ["bottom_center", "pose_fallback"]:
    print(r, " ".join(f"{c}: F1 {out['cond'][f'{r}|{c}']['F1'][0]:.3f} R {out['cond'][f'{r}|{c}']['R'][0]:.3f} FA {out['cond'][f'{r}|{c}']['FA1000'][0]:.0f}" for c in CONDS))
    for c in ("lowlight", "motionblur"):
        v = out["cond"][f"{r}|clean_vs_{c}"]; print(f"   dF1 clean->{c} {v['d']:+.3f} [{v['lo']:+.3f},{v['hi']:+.3f}] p={v['p']:.4f}")
A = json.load(open("analysis_val600.json")); print("factor model:", {k: v for k, v in A["factor_model"].items() if "cond" in k})
json.dump(out, open("extra2_val600.json", "w"), indent=1)
