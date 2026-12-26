import json, numpy as np, matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt, matplotlib.patheffects as pe
exec(open("figs2.py").read().split("R = json.load")[0])  # shared style & colours
def panel(ax, s, x=-0.16, y=1.04):
    ax.text(x, y, s, transform=ax.transAxes, fontsize=8.5, weight="bold", va="bottom", ha="left")
S = json.load(open("scal_summary.json")); runs = json.load(open("scal.json"))["runs"]
fig, axs = plt.subplots(1, 2, figsize=(3.5, 1.75), gridspec_kw=dict(wspace=0.55))
N = [1, 3, 5]; col = {"fifo": ORANGE, "latest": BLUE}; lab = {"fifo": "FIFO", "latest": "Latest-frame mailbox"}
ax = axs[0]
for s in ("fifo", "latest"):
    r = [x for x in S if x["s"] == s]
    ax.plot(N, [x["p99"] / 1000 for x in r], "-o", color=col[s], ms=3.2, lw=1.2, mec="white", mew=0.5)
    ax.plot(N, [x["med"] / 1000 for x in r], "--", color=col[s], lw=0.7)
ax.set_yscale("log"); ax.set_xticks(N); ax.set_xlabel("Cameras (5 fps each)"); ax.set_ylabel("Latency, s (p99 solid, median dashed)", fontsize=6.2)
ax.set_ylim(0.06, 60); ax.grid(axis="y", color="#eeeeee", lw=0.4, which="both"); ax.set_axisbelow(True)
ax.text(3.35, 3.2, "FIFO", color=ORANGE, fontsize=6.2, weight="bold"); ax.text(3.0, 0.45, "Mailbox", color=BLUE, fontsize=6.2, weight="bold")
ax.axvspan(2, 5.3, color="#f4f4f4", zorder=0); ax.text(4.1, 0.075, "overload", fontsize=5.4, color=INK2, ha="center")
ax.set_xlim(0.6, 5.3); panel(ax, "a", x=-0.42)
ax = axs[1]
for s in ("fifo", "latest"):
    r = [x for x in S if x["s"] == s]
    ax.plot(N, [x["tta_med"] / 1000 for x in r], "-o", color=col[s], ms=3.2, lw=1.2, mec="white", mew=0.5)
    for x in r:
        ax.text(x["n"] + 0.12, x["tta_med"] / 1000, f"{x['missed']}/{x['entries']}", fontsize=5.2, color=col[s], va="center",
                path_effects=[pe.withStroke(linewidth=2, foreground="white")])
ax.set_xticks(N); ax.set_xlabel("Cameras (5 fps each)"); ax.set_ylabel("Time to alert, s (median)", fontsize=6.2)
ax.set_ylim(0, 5.2); ax.set_xlim(0.6, 5.9); ax.grid(axis="y", color="#eeeeee", lw=0.4); ax.set_axisbelow(True)
ax.text(0.7, 4.9, "labels: missed / all entries", fontsize=5.2, color=INK2)
panel(ax, "b", x=-0.36)
fig.savefig("F5_scal.png"); print("ok")
