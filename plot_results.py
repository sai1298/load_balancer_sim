"""Charts for the routing-policy comparison.

Reads results/comparison.json. Latency is plotted on a log y-axis because the
whole point of the load sweep is that latency grows by orders of magnitude
approaching saturation -- a linear axis would flatten everything below rho=0.9
into a single indistinguishable line.
"""

import json
import os

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

# Validated categorical slots, fixed order, one hue per policy, never cycled.
PALETTE = {
    "round_robin": "#2a78d6",   # blue
    "random": "#eb6834",        # orange
    "least_loaded": "#1baf7a",  # aqua
    "latency_aware": "#4a3aa7", # violet
}
ORDER = ["round_robin", "random", "least_loaded", "latency_aware"]
SURFACE, INK, INK_2, GRID = "#fcfcfb", "#0b0b0b", "#52514e", "#e3e2dd"


def style(ax, title, xlabel, ylabel, logy=False):
    ax.set_facecolor(SURFACE)
    ax.set_title(title, color=INK, fontsize=11, fontweight="bold", loc="left", pad=10)
    ax.set_xlabel(xlabel, color=INK_2, fontsize=9)
    ax.set_ylabel(ylabel, color=INK_2, fontsize=9)
    if logy:
        ax.set_yscale("log")
    ax.grid(color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    for s in ("left", "bottom"):
        ax.spines[s].set_color(GRID)
    ax.tick_params(colors=INK_2, labelsize=9, length=0)


def main(path="results/comparison.json"):
    with open(path) as f:
        payload = json.load(f)
    agg, cfg = payload["aggregated"], payload["config"]
    loads = sorted({a["rho"] for a in agg})

    def series(policy, key):
        return [next(a for a in agg if a["policy"] == policy and a["rho"] == r)[key]
                for r in loads]

    # ---- Figure 1: latency percentiles vs load (small multiples) ----------
    fig, axes = plt.subplots(1, 3, figsize=(15, 4.4))
    fig.patch.set_facecolor(SURFACE)
    for ax, pct in zip(axes, ["p50", "p95", "p99"]):
        for pol in ORDER:
            ax.plot(loads, series(pol, f"latency_{pct}_ms_mean"),
                    color=PALETTE[pol], linewidth=2, marker="o", markersize=6,
                    markeredgecolor=SURFACE, markeredgewidth=2,
                    label=pol.replace("_", " "))
        ax.axvline(1.0, color=INK_2, linewidth=1, linestyle=":")
        ax.text(1.005, ax.get_ylim()[1] * 0.5, "saturation", rotation=90,
                fontsize=7.5, color=INK_2, va="center")
        style(ax, f"End-to-end latency {pct}", "offered load (fraction of capacity)",
              "ms", logy=True)
    axes[0].legend(frameon=False, fontsize=8.5, loc="upper left")
    fig.suptitle(
        f"Simulated accelerator pool — {cfg['n_workers']} workers, "
        f"{cfg['requests_per_run']} requests/run, {len(cfg['seeds'])} seeds, "
        f"{cfg['pool']}",
        color=INK_2, fontsize=9.5, y=1.0)
    fig.tight_layout()
    fig.savefig("results/latency_vs_load.png", dpi=160, facecolor=SURFACE)
    print("[plot] wrote results/latency_vs_load.png")

    # ---- Figure 2: utilization balance + drop rate ------------------------
    fig2, axes2 = plt.subplots(1, 2, figsize=(11, 4.4))
    fig2.patch.set_facecolor(SURFACE)
    for pol in ORDER:
        axes2[0].plot(loads, series(pol, "utilization_spread_pp_mean"),
                      color=PALETTE[pol], linewidth=2, marker="o", markersize=6,
                      markeredgecolor=SURFACE, markeredgewidth=2,
                      label=pol.replace("_", " "))
        axes2[1].plot(loads, series(pol, "drop_rate_pct_mean"),
                      color=PALETTE[pol], linewidth=2, marker="o", markersize=6,
                      markeredgecolor=SURFACE, markeredgewidth=2,
                      label=pol.replace("_", " "))
    style(axes2[0], "Utilization imbalance (max - min worker)",
          "offered load", "percentage points")
    style(axes2[1], "Dropped requests (queue cap = 64)", "offered load", "% of submitted")
    axes2[0].legend(frameon=False, fontsize=8.5, loc="upper left")
    fig2.tight_layout()
    fig2.savefig("results/utilization_and_drops.png", dpi=160, facecolor=SURFACE)
    print("[plot] wrote results/utilization_and_drops.png")


if __name__ == "__main__":
    os.makedirs("results", exist_ok=True)
    main()
