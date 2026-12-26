"""Fig. 4: scheduling with 1, 3 and 5 simulated cameras."""
import os
BENCH = os.environ.get("BENCH_ROOT", os.path.dirname(os.path.abspath(__file__)))
import json, numpy as np, matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt, matplotlib.patheffects as pe
BLUE, ORANGE, INK, INK2 = "#257de0", "#f47230", "#191919", "#666666"
plt.rcParams.update({"font.family": "sans-serif", "font.sans-serif": ["Liberation Sans", "Arial", "DejaVu Sans"], "font.size": 7,
    "axes.labelsize": 7, "xtick.labelsize": 6.5, "ytick.labelsize": 6.5, "axes.linewidth": 0.5, "xtick.major.width": 0.5,
    "ytick.major.width": 0.5, "xtick.major.size": 2.5, "ytick.major.size": 2.5, "axes.edgecolor": "#444", "xtick.color": "#444",
    "ytick.color": "#444", "axes.spines.top": False, "axes.spines.right": False, "savefig.dpi": 600, "savefig.bbox": "tight", "savefig.pad_inches": 0.02})
S = json.load(open(f"{BENCH}/results/scal2_summary.json")); N = [1, 3, 5]; col = {"fifo": ORANGE, "latest": BLUE}
def panel(ax, s, x): ax.text(x, 1.04, s, transform=ax.transAxes, fontsize=8.5, weight="bold", va="bottom")
fig, axs = plt.subplots(1, 2, figsize=(3.5, 1.9), gridspec_kw=dict(wspace=0.55))
ax = axs[0]
for s in ("fifo", "latest"):
    ax.plot(N, [S[f"{s}|{n}"]["p99"] / 1000 for n in N], "-o", color=col[s], ms=3.2, lw=1.2, mec="white", mew=0.5)
    ax.plot(N, [S[f"{s}|{n}"]["med"] / 1000 for n in N], "--", color=col[s], lw=0.7)
for n in (3, 5):  # 120-s FIFO runs: p99 grows with run length
    ax.plot(n, S[f"fifo|{n}|120"]["p99"] / 1000, "^", color=ORANGE, ms=3.4, mec="white", mew=0.4)
ax.set_yscale("log"); ax.set_xticks(N); ax.set_xlabel("Cameras (5 fps each)"); ax.set_ylabel("Latency, s", fontsize=6.5)
ax.set_ylim(0.04, 200); ax.grid(axis="y", color="#eeeeee", lw=0.4, which="both"); ax.set_axisbelow(True)
ax.axvspan(2, 5.3, color="#f4f4f4", zorder=0); ax.set_xlim(0.6, 5.3)
ax.text(3.75, 1.5, "FIFO", color=ORANGE, fontsize=6.2, weight="bold")
ax.text(3.65, 0.052, "worker overloaded", color=INK2, fontsize=5, ha="center", style="italic"); ax.text(2.95, 0.42, "Mailbox", color=BLUE, fontsize=6.2, weight="bold")
ax.text(0.7, 110, "solid p99, dashed median\n▲ FIFO p99 in 120-s runs", fontsize=5, color=INK2, va="top")
panel(ax, "a", -0.42)
ax = axs[1]
for s in ("fifo", "latest"):
    ax.plot(N, [S[f"{s}|{n}"]["tta_med"] / 1000 for n in N], "-o", color=col[s], ms=3.2, lw=1.2, mec="white", mew=0.5)
    for n in N:
        x = S[f"{s}|{n}"]
        up = s == "fifo"
        ax.text(n + (0.12 if n > 1 else 0.0), x["tta_med"] / 1000 * (1.28 if up else 0.78), f"{x['missed'] + x['unresolved']}/{x['entries']}",
                fontsize=5.2, color=col[s], va="center", ha="left" if n > 1 else "center",
                path_effects=[pe.withStroke(linewidth=2, foreground="white")])
ax.set_yscale("log"); ax.set_xticks(N); ax.set_xlabel("Cameras (5 fps each)"); ax.set_ylabel("Time to alert, s (median)", fontsize=6.5)
ax.set_ylim(0.2, 60); ax.set_xlim(0.6, 5.9); ax.grid(axis="y", color="#eeeeee", lw=0.4, which="both"); ax.set_axisbelow(True)
ax.axvspan(2, 5.9, color="#f4f4f4", zorder=0)
ax.text(3.95, 0.24, "worker overloaded", color=INK2, fontsize=5, ha="center", style="italic")
ax.text(0.7, 50, "labels: entries without an alert / all", fontsize=5, color=INK2, va="top")
panel(ax, "b", -0.36)
fig.savefig(f"{BENCH}/figures/F5v2_scal.png"); print("ok")
