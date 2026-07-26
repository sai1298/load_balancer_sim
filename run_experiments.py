"""Run every routing policy across a sweep of load levels.

Each (policy, rho) cell is repeated over several seeds, because a single
discrete-event run is one sample path and p99 in particular is noisy. Reporting
one seed's p99 as if it were the policy's p99 would be overclaiming; the CSV
keeps every replicate so the spread is visible.
"""

import argparse
import csv
import json
import os

import numpy as np

from load_balancer_sim.simulation import run_simulation
from load_balancer_sim.strategies import ALL_POLICIES

LOADS = [0.50, 0.70, 0.80, 0.90, 0.95, 1.05]
SEEDS = [42, 43, 44, 45, 46]


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--workers", type=int, default=8)
    p.add_argument("--requests", type=int, default=20000)
    p.add_argument("--loads", type=float, nargs="+", default=LOADS)
    p.add_argument("--seeds", type=int, nargs="+", default=SEEDS)
    p.add_argument("--homogeneous", action="store_true",
                   help="equal-speed workers (default pool is heterogeneous)")
    args = p.parse_args()

    os.makedirs("results", exist_ok=True)
    rows = []

    print(f"[sim] {len(ALL_POLICIES)} policies x {len(args.loads)} loads "
          f"x {len(args.seeds)} seeds = "
          f"{len(ALL_POLICIES) * len(args.loads) * len(args.seeds)} runs")
    print(f"[sim] {args.workers} workers, {args.requests} requests/run, "
          f"pool={'homogeneous' if args.homogeneous else 'heterogeneous'}")

    for rho in args.loads:
        for pname, factory in ALL_POLICIES.items():
            for seed in args.seeds:
                r = run_simulation(
                    factory, n_workers=args.workers, rho=rho,
                    n_requests=args.requests, seed=seed,
                    heterogeneous=not args.homogeneous,
                )
                r.pop("per_worker_completed", None)
                r.pop("per_worker_speed", None)
                rows.append(r)
            sub = [r for r in rows if r["policy"] == pname and r["rho"] == rho]
            print(f"[sim] rho={rho:.2f} {pname:14s} "
                  f"p50={np.mean([r['latency_p50_ms'] for r in sub]):8.2f}ms  "
                  f"p95={np.mean([r['latency_p95_ms'] for r in sub]):8.2f}ms  "
                  f"p99={np.mean([r['latency_p99_ms'] for r in sub]):9.2f}ms  "
                  f"util={np.mean([r['utilization_mean_pct'] for r in sub]):5.1f}%  "
                  f"drop={np.mean([r['drop_rate_pct'] for r in sub]):5.2f}%")

    with open("results/raw_runs.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)
    print(f"\n[sim] wrote results/raw_runs.csv ({len(rows)} runs)")

    # ---- aggregate across seeds -------------------------------------------
    agg = []
    metrics = ["latency_p50_ms", "latency_p95_ms", "latency_p99_ms",
               "latency_mean_ms", "utilization_mean_pct", "utilization_spread_pp",
               "drop_rate_pct", "throughput_rps"]
    for rho in args.loads:
        for pname in ALL_POLICIES:
            sub = [r for r in rows if r["policy"] == pname and r["rho"] == rho]
            rec = {"policy": pname, "rho": rho, "n_seeds": len(sub)}
            for m in metrics:
                vals = np.array([r[m] for r in sub], dtype=float)
                rec[f"{m}_mean"] = float(vals.mean())
                rec[f"{m}_std"] = float(vals.std(ddof=1)) if vals.size > 1 else 0.0
            agg.append(rec)

    with open("results/aggregated.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(agg[0].keys()))
        w.writeheader()
        w.writerows(agg)

    # ---- headline comparison: each policy vs round-robin -------------------
    comparison = []
    for rho in args.loads:
        rr = next(a for a in agg if a["policy"] == "round_robin" and a["rho"] == rho)
        for pname in ALL_POLICIES:
            a = next(x for x in agg if x["policy"] == pname and x["rho"] == rho)
            comparison.append({
                "rho": rho, "policy": pname,
                "p99_ms": a["latency_p99_ms_mean"],
                "p99_std": a["latency_p99_ms_std"],
                "p99_reduction_vs_rr_pct":
                    100 * (1 - a["latency_p99_ms_mean"] / rr["latency_p99_ms_mean"]),
                "p50_ms": a["latency_p50_ms_mean"],
                "p50_reduction_vs_rr_pct":
                    100 * (1 - a["latency_p50_ms_mean"] / rr["latency_p50_ms_mean"]),
                "drop_rate_pct": a["drop_rate_pct_mean"],
                "util_spread_pp": a["utilization_spread_pp_mean"],
            })

    with open("results/comparison.json", "w") as f:
        json.dump({
            "config": {
                "n_workers": args.workers, "requests_per_run": args.requests,
                "seeds": args.seeds, "loads": args.loads,
                "pool": "homogeneous" if args.homogeneous else
                        "heterogeneous (speeds 1.0/1.0/1.0/1.0/0.7/0.7/1.4/1.4)",
                "base_service_s": 0.050, "cost_dist": "lognormal(mu=0, sigma=0.5)",
                "queue_cap_per_worker": 64,
            },
            "comparison": comparison,
            "aggregated": agg,
        }, f, indent=2)

    print("[sim] wrote results/aggregated.csv and results/comparison.json")
    print("\n[sim] p99 reduction vs round-robin")
    for rho in args.loads:
        line = f"[sim] rho={rho:.2f}  "
        for pname in ALL_POLICIES:
            if pname == "round_robin":
                continue
            c = next(x for x in comparison if x["rho"] == rho and x["policy"] == pname)
            line += f"{pname}={c['p99_reduction_vs_rr_pct']:+6.1f}%  "
        print(line)


if __name__ == "__main__":
    main()
