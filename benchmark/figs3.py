import os
BENCH = os.environ.get("BENCH_ROOT", os.path.dirname(os.path.abspath(__file__)))
import os
"""Figures for the revised manuscript, independent test set (val600)."""
import json, numpy as np, matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt, matplotlib.patheffects as pe
from matplotlib.lines import Line2D
from evaluate import MODELS, NAMES, CONDS
from analysis import Data, met

OUT = f"{BENCH}/"
BLUE, ORANGE, GRAY, INK, INK2, GREEN = "#257de0", "#f47230", "#a3a3a3", "#191919", "#666666", "#0f9d58"
HL = {"yolo26n": BLUE, "yolov8n": ORANGE}
HALO = [pe.withStroke(linewidth=2.2, foreground="white")]
plt.rcParams.update({
    "font.family": "sans-serif", "font.sans-serif": ["Liberation Sans", "Arial", "DejaVu Sans"],
    "font.size": 7, "axes.labelsize": 7, "xtick.labelsize": 6.5, "ytick.labelsize": 6.5,
    "axes.linewidth": 0.5, "xtick.major.width": 0.5, "ytick.major.width": 0.5, "xtick.major.size": 2.5, "ytick.major.size": 2.5,
    "axes.edgecolor": "#444", "xtick.color": "#444", "ytick.color": "#444", "axes.labelcolor": INK,
    "axes.spines.top": False, "axes.spines.right": False, "savefig.dpi": 600, "savefig.bbox": "tight", "savefig.pad_inches": 0.02})
AP = json.load(open(OUT + "ap_val600.json")); A = json.load(open(OUT + "analysis_val600.json"))
D = Data("val600")


def panel(ax, s, x=-0.16, y=1.04):
    ax.text(x, y, s, transform=ax.transAxes, fontsize=8.5, weight="bold", va="bottom", ha="left")


fig, axs = plt.subplots(1, 3, figsize=(7.16, 2.15), gridspec_kw=dict(width_ratios=[1, 1.15, 1.0], wspace=0.48))
# (a) AP vs condition
ax = axs[0]; xs = np.arange(4)
for m in [m for m in MODELS if m not in HL] + ["yolov8n", "yolo26n"]:
    v = [AP[f"{m}|{c}"]["ap"] for c in CONDS]; col = HL.get(m, GRAY)
    ax.plot(xs, v, "-", color=col, lw=1.4 if m in HL else 0.7, zorder=3 if m in HL else 2)
    ax.plot(xs, v, "o", ms=3.2 if m in HL else 2.2, color=col, mec="white", mew=0.5, zorder=4 if m in HL else 2)
ax.set_xticks(xs); ax.set_xticklabels(["Clean", "JPEG\nq=65", "Low\nlight", "Motion\nblur"])
ax.set_ylabel("Person AP@[.5:.95]"); ax.set_ylim(0.35, 0.6); ax.set_xlim(-0.25, 3.3)
ax.grid(axis="y", color="#e6e6e6", lw=0.4); ax.set_axisbelow(True)
ax.text(1.5, 0.592, "YOLO26n", color=BLUE, fontsize=6.2, weight="bold")
ax.text(1.5, 0.577, "YOLOv8n", color=ORANGE, fontsize=6.2, weight="bold")
ax.text(1.5, 0.562, "other 5", color=GRAY, fontsize=6.2)
ax.text(2.45, 0.357, "YOLOv5n-u", fontsize=5.6, color=INK2)
panel(ax, "a", x=-0.27)

# (b) precision-recall plane: 6 box rules (dots: 7 det x 4 cond; diamonds: oracle) + pose (stars)
ax = axs[1]
f1 = np.linspace(0.01, 1, 300)
for F in (0.6, 0.7, 0.8, 0.9):
    r = f1[f1 > F / (2 - F) + 1e-3]; ax.plot(r, F * r / (2 * r - F), color="#e9e9e9", lw=0.5, zorder=0)
    ax.text(F / (2 - F) + 0.008, 1.005, f"F1 {F}", fontsize=4.8, color="#b0b0b0", va="bottom")
rules = [("bbox_overlap", "Bbox-overlap", ORANGE), ("bottom_strip", "Bottom strip", "#444444"), ("three_point_any", "3-point any", "#777777"),
         ("bottom_center", "Bottom-centre", "#999999"), ("three_point_majority", "3-point ≥2", "#aaaaaa"), ("three_point_all", "3-point all", "#bbbbbb")]
POS = {"bbox_overlap": (0.80, 0.625, False), "bottom_strip": (0.66, 0.935, False), "three_point_any": (0.80, 0.758, False),
       "bottom_center": (0.575, 0.80, True), "three_point_majority": (0.575, 0.84, True), "three_point_all": (0.47, 0.962, False)}
for key, name, col in rules:
    S = np.array([[D.csum([f"{m}|{c}|{key}"]).sum(0)] for m in MODELS for c in CONDS])[:, 0]; mm = met(S)
    ax.scatter(mm["R"], mm["P"], s=3.2, color=col, alpha=0.35, lw=0)
    o = A["rules_oracle"][key]
    ax.plot(o["R"][0], o["P"][0], "D", ms=3.6, color=col, mec="white", mew=0.6, zorder=4)
    tx, ty, lead = POS[key]
    ax.annotate(name, (o["R"][0], o["P"][0]), xytext=(tx, ty), textcoords="data", fontsize=5.8, path_effects=HALO, zorder=6, va="center", ha="right" if lead else "left",
                color=col if key == "bbox_overlap" else INK2, weight="bold" if key == "bbox_overlap" else "normal",
                arrowprops=dict(arrowstyle="-", lw=0.4, color="#9a9a9a", shrinkA=1, shrinkB=2) if lead else None)
for pm, mk in (("yolo26n-pose", "*"), ("yolo11n-pose", "*")):
    S = np.array([D.csum([f"{pm}|{c}|pose_fallback"]).sum(0) for c in CONDS]); mm = met(S)
    ax.scatter(mm["R"], mm["P"], s=22 if pm == "yolo26n-pose" else 14, marker=mk, color=GREEN, alpha=1 if pm == "yolo26n-pose" else 0.55,
               edgecolor="white", lw=0.4, zorder=5)
ax.text(0.79, 0.975, "Pose + fallback", fontsize=5.8, color=GREEN, weight="bold", path_effects=HALO, va="center")
ax.set_xlim(0.3, 1.02); ax.set_ylim(0.5, 1.03); ax.set_xlabel("Recall (occupied zones flagged)"); ax.set_ylabel("Precision")
ax.legend(handles=[Line2D([], [], marker="D", ls="", ms=3.4, color="#777", mec="white", mew=0.5, label="annotated boxes"),
                   Line2D([], [], marker="o", ls="", ms=2.2, color="#777", alpha=0.5, label="7 detectors × 4 conditions"),
                   Line2D([], [], marker="*", ls="", ms=5, color=GREEN, label="YOLO-Pose, 4 conditions")],
          loc="lower left", fontsize=5.1, frameon=False, handletextpad=0.2, borderaxespad=0.2)
panel(ax, "b", x=-0.22)

# (c) forest plot: zone F1 (3-point any) difference vs YOLOv8n, 95% and 90% CI, equivalence margin
ax = axs[2]
cmp = A["detectors_vs_v8n"]; ms = [m for m in MODELS if m != "yolov8n"]
ax.axvspan(-0.03, 0.03, color="#eef4fc", zorder=0); ax.axvline(0, color="#999", lw=0.5)
for i, m in enumerate(ms):
    v = cmp[m]; y = len(ms) - 1 - i; col = HL.get(m, INK2)
    ax.plot([v["lo"], v["hi"]], [y, y], color=col, lw=0.7)
    ax.plot([v["lo90"], v["hi90"]], [y, y], color=col, lw=2.2, solid_capstyle="butt")
    ax.plot(v["d"], y, "o", ms=3.2, color=col, mec="white", mew=0.5, zorder=3)
ax.set_yticks(range(len(ms))); ax.set_yticklabels([NAMES[m] for m in ms][::-1])
ax.set_xlim(-0.045, 0.045); ax.set_xticks([-0.03, 0, 0.03]); ax.set_xticklabels(["−0.03", "0", "+0.03"])
ax.set_xlabel("Δ zone F1 vs YOLOv8n"); ax.tick_params(axis="y", length=0)
ax.text(0, len(ms) - 0.35, "equivalence margin", fontsize=5.2, color=BLUE, ha="center")
ax.spines["left"].set_visible(False)
panel(ax, "c", x=-0.42)
fig.savefig(OUT + "F3v2_results.png"); plt.close(fig); print("ok")
