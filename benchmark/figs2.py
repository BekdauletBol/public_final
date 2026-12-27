import os
BENCH = os.environ.get("BENCH_ROOT", os.path.dirname(os.path.abspath(__file__)))
import os
import json, sys, numpy as np, cv2, matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.patheffects as pe
HALO = [pe.withStroke(linewidth=2.2, foreground="white")]
from matplotlib.patches import FancyBboxPatch, Polygon as MPoly, Rectangle
sys.path.insert(0, f"{BENCH}/../backend")
from evaluate import MODELS, NAMES, CONDS

OUT = f"{BENCH}/"
BLUE, ORANGE, GRAY, INK, INK2 = "#257de0", "#f47230", "#a3a3a3", "#191919", "#666666"
HL = {"yolo26n": BLUE, "yolov8n": ORANGE}
plt.rcParams.update({
    "font.family": "sans-serif", "font.sans-serif": ["Liberation Sans", "Arial", "DejaVu Sans"],
    "font.size": 7, "axes.labelsize": 7, "xtick.labelsize": 6.5, "ytick.labelsize": 6.5,
    "axes.linewidth": 0.5, "xtick.major.width": 0.5, "ytick.major.width": 0.5,
    "xtick.major.size": 2.5, "ytick.major.size": 2.5, "axes.edgecolor": "#444",
    "xtick.color": "#444", "ytick.color": "#444", "axes.labelcolor": INK,
    "axes.spines.top": False, "axes.spines.right": False, "savefig.dpi": 600,
    "savefig.bbox": "tight", "savefig.pad_inches": 0.02})
R = json.load(open(OUT + "results.json")); L = json.load(open(OUT + "latency.json")); Z = json.load(open(OUT + "zone2.json"))


def panel(ax, s, x=-0.16, y=1.04):
    ax.text(x, y, s, transform=ax.transAxes, fontsize=8.5, weight="bold", va="bottom", ha="left")


# ---------------- Fig. 1 architecture ----------------
fig = plt.figure(figsize=(7.16, 1.55))
ax = fig.add_axes([0, 0, 1, 1]); ax.set_xlim(0, 143); ax.set_ylim(0, 31); ax.axis("off")


def node(x, y, w, h, t, s, accent=False):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0,rounding_size=1.3",
                                fc="#eef4fc" if accent else "#f6f6f6", ec=BLUE if accent else "#9a9a9a", lw=0.9 if accent else 0.5))
    ax.text(x + w / 2, y + h - 2.6, t, ha="center", va="top", fontsize=7, weight="bold", color=INK)
    ax.text(x + w / 2, y + 2.1, s, ha="center", va="bottom", fontsize=5.8, color=INK2, linespacing=1.25)


def edge(a, b, txt=None, dy=1.1):
    ax.annotate("", b, a, arrowprops=dict(arrowstyle="-|>,head_length=0.35,head_width=0.18", lw=0.6, color="#555", shrinkA=0, shrinkB=0))
    if txt: ax.text((a[0] + b[0]) / 2, (a[1] + b[1]) / 2 + dy, txt, ha="center", fontsize=5.6, color=INK2, style="italic")


ax.add_patch(Rectangle((23.5, 1.2), 96.5, 28.6, fc="none", ec="#c9c9c9", lw=0.5, ls=(0, (3, 2))))
ax.text(24.5, 28.4, "Processing server (one laptop: Apple MPS / CUDA / CPU)", fontsize=5.8, color=INK2, va="top")
node(1, 16, 18, 11, "Phone 1", "browser getUserMedia\nJPEG frames")
node(1, 3, 18, 11, "Phone N", "no app install\nPIN / QR pairing")
node(27, 8, 17, 13, "WSS ingest", "first-message auth\nrate limiting")
node(48, 8, 17, 13, "Mailbox", "latest frame per\ncamera, round-robin")
node(69, 8, 17, 13, "Detector", "YOLO nano, person\nconf ≥ 0.30, 640 px", accent=True)
node(90, 8, 13, 13, "Zone rule", "6 rules, e.g.\nfoot-point PIP", accent=True)
node(106, 8, 12, 13, "Events", "hysteresis\nenter / clear")
node(124, 8, 18, 13, "Dashboard", "live overlays, zones,\nevents, metrics")
edge((19.3, 21.5), (26.8, 16.5), "wss://", dy=1.6); edge((19.3, 8.5), (26.8, 12.5))
edge((44.2, 14.5), (47.8, 14.5)); edge((65.2, 14.5), (68.8, 14.5)); edge((86.2, 14.5), (89.8, 14.5))
edge((103.2, 14.5), (105.8, 14.5)); edge((118.2, 14.5), (123.8, 14.5), "wss://", dy=1.6)
ax.text(87.5, 5.6, "varied in this study", ha="center", fontsize=5.6, color=BLUE)
fig.savefig(OUT + "F1_arch.png"); plt.close(fig)

# ---------------- Fig. 2 qualitative ----------------
from publicsafe.core.rules import ZonePolygon, RuleId
from publicsafe.core.models import Detection
k = "000000000532"
img = cv2.cvtColor(cv2.imread(f"{OUT}data/coco128/images/train2017/{k}.jpg"), cv2.COLOR_BGR2RGB)
H, W = img.shape[:2]
zone = [(95, 300), (330, 290), (345, 352), (80, 380)]
Zp = ZonePolygon([(x / W, y / H) for x, y in zone], W, H)
p = json.load(open(OUT + "preds/yolo26n__clean.json"))[k]
dets = [Detection(tuple(b), c) for b, c in zip(p["xyxy"], p["conf"]) if c >= 0.30]
ankles = [[(283.0, 364.0), (296.0, 378.0)], [(143.0, 354.0), (153.0, 357.0)]]
fig, axs = plt.subplots(1, 2, figsize=(3.5, 1.42))
for ax, rule, title in [(axs[0], RuleId.BBOX_OVERLAP, "Bbox-overlap"), (axs[1], RuleId.THREE_POINT_ANY, "Foot-point (3-point any)")]:
    ax.imshow(img); ax.set_xlim(40, 400); ax.set_ylim(410, 200); ax.axis("off")
    ax.add_patch(MPoly(zone, closed=True, fc=(1, 1, 1, 0.28), ec="white", lw=0.9, ls=(0, (3, 1.5))))
    for d in dets:
        hit = Zp.rules_for(d)[rule]; x1, y1, x2, y2 = d.bbox_xyxy
        col = "#ec4647" if hit else "#4fd18b"
        ax.add_patch(Rectangle((x1, y1), x2 - x1, y2 - y1, fill=False, ec=col, lw=1.0))
        if rule != RuleId.BBOX_OVERLAP:
            for (ax_, ay) in d.anchors.values(): ax.plot(ax_, ay, "o", ms=2.2, mfc=col, mec="white", mew=0.4)
        ax.text(x1, y1 - 4, "ALERT" if hit else "clear", fontsize=5.2, color="white", weight="bold",
                bbox=dict(fc=col, ec="none", pad=0.8))
    for a in ankles:
        for x, y in a: ax.plot(x, y, "x", ms=3, mew=0.8, color="#ffd34d")
    ax.set_title(title, fontsize=7, pad=2, color=INK)
fig.subplots_adjust(wspace=0.04, left=0, right=1, top=0.88, bottom=0)
fig.savefig(OUT + "F2_qual.png"); plt.close(fig)

# ---------------- Fig. 3 results (wide, 3 panels) ----------------
fig, axs = plt.subplots(1, 3, figsize=(7.16, 2.05), gridspec_kw=dict(width_ratios=[1, 1.05, 1.05], wspace=0.42))
# (a) AP vs condition
ax = axs[0]; xs = np.arange(4)
order = [m for m in MODELS if m not in HL] + ["yolov8n", "yolo26n"]
for m in order:
    v = [R["det"][f"{m}|{c}"]["ap5095"] for c in CONDS]
    col = HL.get(m, GRAY); lw = 1.4 if m in HL else 0.7
    ax.plot(xs, v, "-", color=col, lw=lw, zorder=3 if m in HL else 2)
    ax.plot(xs, v, "o", ms=3.2 if m in HL else 2.2, color=col, mec="white", mew=0.5, zorder=4 if m in HL else 2)
ax.set_xticks(xs); ax.set_xticklabels(["Clean", "JPEG\nq=65", "Low\nlight", "Motion\nblur"])
ax.set_ylabel("Person AP@[.5:.95]"); ax.set_ylim(0.32, 0.57); ax.set_xlim(-0.25, 3.3)
ax.grid(axis="y", color="#e6e6e6", lw=0.4); ax.set_axisbelow(True)
ax.text(2.55, 0.326, "YOLOv5n-u", fontsize=5.6, color=INK2, va="center")
ax.text(1.55, 0.555, "YOLO26n", color=BLUE, fontsize=6.2, weight="bold")
ax.text(1.55, 0.538, "YOLOv8n", color=ORANGE, fontsize=6.2, weight="bold")
ax.text(1.55, 0.521, "other 5", color=GRAY, fontsize=6.2)
panel(ax, "a", x=-0.27)
# (b) accuracy-latency
ax = axs[1]
lab = {"yolov5nu": (-14, 4), "yolov8n": (-14, -9), "yolov9t": (-10, -9.5), "yolov10n": (4, 3.5), "yolo11n": (4, -8.5), "yolo12n": (-12, -9), "yolo26n": (-12, 5)}
for m in MODELS:
    lat = np.array(L[m]["lat_ms"]); x = np.median(lat); q1, q3 = np.percentile(lat, [25, 75]); y = R["det"][f"{m}|jpeg65"]["ap5095"]
    col = HL.get(m, GRAY)
    ax.plot([q1, q3], [y, y], color=col, lw=0.8, alpha=0.9, solid_capstyle="butt")
    ax.plot(x, y, "o", ms=4 if m in HL else 3, color=col, mec="white", mew=0.6, zorder=3)
    ax.annotate(NAMES[m], (x, y), xytext=lab[m], textcoords="offset points", fontsize=5.8, path_effects=HALO,
                color=col if m in HL else INK2, weight="bold" if m in HL else "normal")
ax.set_xlabel("CPU latency per frame, ms (median, IQR)"); ax.set_ylabel("AP@[.5:.95], JPEG q=65")
ax.set_xlim(47, 83); ax.set_ylim(0.485, 0.548)
ax.grid(color="#eeeeee", lw=0.4); ax.set_axisbelow(True)
panel(ax, "b", x=-0.25)
# (c) precision-recall of zone rules
ax = axs[2]
f1 = np.linspace(0.01, 1, 200)
for F in (0.7, 0.8, 0.9):
    r = f1[f1 > F / (2 - F) + 1e-3]; pr = F * r / (2 * r - F)
    ax.plot(r, pr, color="#e9e9e9", lw=0.5, zorder=0)
    rt = F * 1.0 / (2 * 1.0 - F) if False else F / (2 - F)
    ax.text(rt + 0.01, 1.005, f"F1 {F}", fontsize=4.8, color="#b0b0b0", ha="left", va="bottom")
rules = [("bbox_overlap", "Bbox-overlap", ORANGE), ("three_point_any", "3-point any", BLUE),
         ("bottom_strip", "Bottom strip", "#555555"), ("bottom_center", "Bottom-centre", "#7d7d7d"),
         ("three_point_majority", "3-point ≥2", "#9a9a9a"), ("three_point_all", "3-point all", "#b5b5b5")]
offs = {"bbox_overlap": (-30, 7), "three_point_any": (5, -2), "bottom_strip": (5, 1), "bottom_center": (-43, -9),
        "three_point_majority": (-38, 3), "three_point_all": (5, -1)}
for key, name, col in rules:
    P = [Z[f"{m}|{c}"][key]["P"] for m in MODELS for c in CONDS]; Rr = [Z[f"{m}|{c}"][key]["R"] for m in MODELS for c in CONDS]
    ax.scatter(Rr, P, s=3.2, color=col, alpha=0.28, lw=0)
    o = Z["oracle"][key]
    ax.plot(o["R"], o["P"], "D", ms=3.6, color=col, mec="white", mew=0.6, zorder=4)
    ax.annotate(name, (o["R"], o["P"]), xytext=offs[key], textcoords="offset points", fontsize=5.8, path_effects=HALO, zorder=6,
                color=col if key in ("bbox_overlap", "three_point_any") else INK2,
                weight="bold" if key in ("bbox_overlap", "three_point_any") else "normal")
ax.set_xlim(0.25, 1.03); ax.set_ylim(0.44, 1.03)
ax.set_xlabel("Recall (zone occupancy)"); ax.set_ylabel("Precision")
from matplotlib.lines import Line2D
ax.legend(handles=[Line2D([], [], marker="D", ls="", ms=3.4, color="#777", mec="white", mew=0.5, label="ground-truth boxes"),
                   Line2D([], [], marker="o", ls="", ms=2.2, color="#777", alpha=0.5, label="7 detectors × 4 conditions")],
          loc="lower left", fontsize=5.2, frameon=False, handletextpad=0.2, borderaxespad=0.2)
panel(ax, "c", x=-0.25)
fig.savefig(OUT + "F3_results.png"); plt.close(fig)
print("ok")
