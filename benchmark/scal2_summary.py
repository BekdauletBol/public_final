"""Summary of the scheduling experiment (Table V, text of Section V-D): latency, FIFO growth rate, time to alert, unresolved entries,
exact 95% upper bound for 0 missed mailbox entries."""
import os
BENCH = os.environ.get("BENCH_ROOT", os.path.dirname(os.path.abspath(__file__)))
import json, numpy as np
R60 = json.load(open(f"{BENCH}/results/scal2_60.json")); R120 = json.load(open(f"{BENCH}/results/scal2_120.json"))
out = {}
def summ(runs, n):
    L = np.concatenate([r["lat"] for r in runs]); T = np.concatenate([r["tta"] for r in runs]) if any(r["tta"] for r in runs) else np.array([np.nan])
    slopes = []
    for r in runs:  # latency vs capture time slope (s per s)
        fr = np.array(r["frames"]);
        if len(fr) > 10:
            cap = (fr[:, 0] - fr[0, 0]) / 1000; lat = (fr[:, 1] - fr[:, 0]) / 1000
            slopes.append(np.polyfit(cap, lat, 1)[0])
    return dict(n=n, med=float(np.median(L)), p95=float(np.percentile(L, 95)), p99=float(np.percentile(L, 99)),
                p99_runs=[float(np.percentile(r["lat"], 99)) for r in runs],
                fps_cam=float(np.mean([r["fps_proc"] for r in runs]) / n), fps_total=float(np.mean([r["fps_proc"] for r in runs])),
                unproc=float(np.mean([r["drop_frac"] for r in runs])), tta_med=float(np.nanmedian(T)), tta_p95=float(np.nanpercentile(T, 95)),
                entries=int(sum(r["entries"] for r in runs)), missed=int(sum(r["missed"] for r in runs)),
                unresolved=int(sum(r["unresolved"] for r in runs)), growth_s_per_s=float(np.mean(slopes)) if slopes else float("nan"))
for n in (1, 3, 5):
    for s in ("fifo", "latest"):
        out[f"{s}|{n}"] = summ([r for r in R60["runs"] if r["ncam"] == n and r["strategy"] == s], n)
for n in (3, 5):
    out[f"fifo|{n}|120"] = summ([r for r in R120["runs"] if r["ncam"] == n], n)
out["capacity_fps"] = float(np.mean([out[f"{s}|{n}"]["fps_total"] for s in ("fifo", "latest") for n in (3, 5)]))
out["latest_p99_max_s"] = max(out[f"latest|{n}"]["p99"] for n in (1, 3, 5)) / 1000
nm = out["latest|3"]["entries"] + out["latest|5"]["entries"]; km = out["latest|3"]["missed"] + out["latest|3"]["unresolved"] + out["latest|5"]["missed"] + out["latest|5"]["unresolved"]
out["mailbox_overload_entries"] = nm; out["mailbox_overload_missed"] = km
out["mailbox_missed_ub95"] = float(1 - 0.025 ** (1 / nm)) if km == 0 else None   # exact two-sided 95% Clopper-Pearson upper bound for 0/n
out["meta"] = R60["meta"]
json.dump(out, open(f"{BENCH}/results/scal2_summary.json", "w"), indent=1)
for k, v in out.items():
    if isinstance(v, dict) and "med" in v:
        print(f"{k:12s} med={v['med']:.0f} p99={v['p99']:.0f} fps/cam={v['fps_cam']:.2f} unproc={v['unproc']:.2f} tta={v['tta_med']:.0f} "
              f"miss={v['missed']} unres={v['unresolved']}/{v['entries']} growth={v['growth_s_per_s']:.3f}")
print({k: out[k] for k in ("capacity_fps", "latest_p99_max_s", "mailbox_overload_entries", "mailbox_overload_missed", "mailbox_missed_ub95")})
