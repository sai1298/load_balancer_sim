
 Distributed Inference Load Balancer — Routing-Policy Comparison (SimPy)
===============================================================================

round-robin  vs  random  vs  least-loaded  vs  latency-aware

A discrete-event simulation that compares request-routing policies across a
pool of simulated inference accelerators under a controlled arrival process.

-------------------------------------------------------------------------------
 THIS IS A SIMULATION, NOT REAL HARDWARE
-------------------------------------------------------------------------------
"Accelerator" here means a single-server FIFO queue plus a service-time
distribution. No GPU is used and no model is executed. What is measured is the
behaviour of the *scheduling policies* under an identical arrival stream.

That is exactly why a simulator is the right tool: every policy sees a
byte-identical request stream for a given seed, which cannot be arranged on
real hardware. A CPU runtime is correct — a GPU would not speed anything up
and would invalidate the latency measurements.


-------------------------------------------------------------------------------
 WHAT THE EXPERIMENT ASKS
-------------------------------------------------------------------------------
Given a pool of workers with *unequal* speeds (a heterogeneous pool), how much
does the routing policy matter for tail latency, utilization balance, and
dropped requests — especially as offered load approaches and exceeds capacity?

Round-robin is the baseline: perfectly fair in request *count* but blind to
both queue state and worker speed, so it hands slow workers exactly as much
work as fast ones. The other three policies are measured against that failure
mode.


-------------------------------------------------------------------------------
 REPOSITORY LAYOUT
-------------------------------------------------------------------------------
load_balancer_sim/
    __init__.py
    simulation.py            Discrete-event core: workers, arrivals, metrics.
    strategies/
        __init__.py          Exposes ALL_POLICIES registry.
        round_robin.py       Baseline: fixed cyclic order.
        random_choice.py     Uniform random reference point.
        least_loaded.py      Shortest instantaneous queue wins.
        latency_aware.py     EWMA-latency x queue-depth score; lowest wins.

run_experiments.py           Sweeps every policy over a range of load levels,
                             repeats each cell over multiple seeds, writes CSVs
                             and comparison.json.
plot_results.py              Charts from results/comparison.json.
colab_04_load_balancer.ipynb Self-contained notebook (writes the source files,
                             runs the sweep, renders results, zips output).
results/                     Generated output (created on first run).
README.txt                   This file.

NOTE ON IMPORTS
    run_experiments.py imports `load_balancer_sim.simulation` and
    `load_balancer_sim.strategies`, so it expects the package layout above and
    should be run from the directory that CONTAINS load_balancer_sim/.
    The Colab notebook uses a flatter layout (simulation.py and strategies/ at
    top level) because it writes those files into the working directory itself.


-------------------------------------------------------------------------------
 REQUIREMENTS
-------------------------------------------------------------------------------
Python 3.10+ (the code uses `list[float | None]` style annotations)
    simpy
    numpy
    matplotlib      (plotting only)
    pandas          (notebook result tables only)

Install:
    pip install simpy numpy matplotlib pandas


-------------------------------------------------------------------------------
 HOW TO RUN
-------------------------------------------------------------------------------
Option A — Colab (easiest)
    Open colab_04_load_balancer.ipynb and Runtime -> Run all.
    Default CPU runtime is correct. ~5-10 minutes for 120 runs.

Option B — Local

    1. Run the full sweep (heterogeneous pool is the default):
           python run_experiments.py --workers 8 --requests 20000

    2. Render the charts:
           python plot_results.py

    3. (Ablation) Repeat on an equal-speed pool to check that latency-aware
       loses its edge when there is no speed difference left to exploit:
           python run_experiments.py --workers 8 --requests 20000 --homogeneous

Useful flags for run_experiments.py:
    --workers N          number of workers            (default 8)
    --requests N         requests per run             (default 20000)
    --loads R1 R2 ...    offered-load levels to sweep (default 0.50 0.70 0.80
                                                       0.90 0.95 1.05)
    --seeds S1 S2 ...    replicate seeds              (default 42 43 44 45 46)
    --homogeneous        equal-speed workers (default pool is heterogeneous)


-------------------------------------------------------------------------------
 THE MODEL
-------------------------------------------------------------------------------
Arrivals       Poisson process (exponential inter-arrival times) at rate
               lambda = rho * pool_capacity.
Request cost   Lognormal(mu=0, sigma=0.5) multiplier on a 50 ms base service
               time, modelling how inference latency varies with sequence
               length. E[cost] = exp(sigma^2/2) is accounted for when computing
               capacity, so nominal rho reflects true offered load.
Workers        N independent single-server FIFO queues (simpy.Resource,
               capacity 1). Heterogeneous default speeds cycle through
               1.0/1.0/1.0/1.0/0.7/0.7/1.4/1.4 (fixed, not random, so the
               heterogeneity is identical across policies and loads).
Routing        A policy picks the destination worker AT ARRIVAL TIME and the
               request is committed to that queue. No work stealing, no
               re-routing — this is the constraint that makes the policy choice
               matter.
Queue cap      64 per worker. A request arriving at a full queue is dropped,
               which is how the sim exhibits saturation rather than unbounded
               latency growth.

rho (offered load) is a fraction of aggregate service capacity, so rho=0.95
means requests arrive at 95% of the rate the pool can serve. The default sweep
includes rho=1.05 — deliberately past saturation, where the policies separate
most and where queue-cap drops appear.


-------------------------------------------------------------------------------
 THE POLICIES
-------------------------------------------------------------------------------
Every policy implements the same two-method interface, so the simulator treats
them interchangeably and no policy gets an incidental advantage from a
different code path:

    select(workers, cost, now)      -> worker index   (called at arrival)
    on_complete(wid, latency, now)  -> None            (called at completion)

round_robin    Cycle through workers in fixed order. Fair in request count,
               blind to queue state and speed.
random         Uniform random choice on its own RNG stream (so it cannot
               perturb the arrival process). A reference point that isolates
               how much improvement comes from real load awareness versus
               merely breaking round-robin's lockstep.
least_loaded   Route to the shortest instantaneous queue (queued + in-service);
               ties break to lowest index (deterministic). Sees how MANY
               requests are queued, but not how expensive they are or how fast
               the worker is.
latency_aware  Keeps an EWMA (alpha=0.2) of each worker's observed end-to-end
               latency and scores workers by (queue_len + 1) * ewma_latency;
               lowest score wins. Cold-start EWMA is seeded optimistically
               (fastest observed) so every worker gets probed early. It only
               uses feedback a real load balancer would also have — completion
               latencies of requests it already dispatched — and never reads
               the hidden `speed` parameter.


-------------------------------------------------------------------------------
 METHODOLOGY NOTES (why results are trustworthy)
-------------------------------------------------------------------------------
* Multiple seeds per cell. Each (policy, rho) pair is repeated over several
  seeds because one discrete-event run is a single sample path and p99 in
  particular is noisy. results/raw_runs.csv keeps every replicate so the
  spread is visible; aggregated.csv reports mean and std (ddof=1) per metric.
  Reporting one seed's p99 as the policy's p99 would be overclaiming.
* Identical stream. The same seed produces the same arrival times and request
  costs for every policy, so policies are compared on the exact same input.
* Falsifiable claim. The homogeneous ablation exists so the "latency-aware
  helps on heterogeneous pools" claim is tested, not assumed — its edge should
  largely disappear when all workers are equal.


-------------------------------------------------------------------------------
 OUTPUT FILES (written to results/)
-------------------------------------------------------------------------------
raw_runs.csv                Every individual run (one row per policy/rho/seed).
aggregated.csv              Per (policy, rho) mean and std across seeds.
comparison.json             Config + per-policy headline comparison vs
                            round-robin (p50/p99 reduction, drop rate,
                            utilization spread) + full aggregated block.
latency_vs_load.png         p50 / p95 / p99 latency vs offered load
                            (log y-axis; saturation line marked at rho=1.0).
utilization_and_drops.png   Utilization imbalance (max-min worker) and dropped
                            requests vs offered load.

Homogeneous ablation output is saved separately as
comparison_homogeneous.json and aggregated_homogeneous.csv.

Latency is plotted on a log y-axis on purpose: latency grows by orders of
magnitude approaching saturation, and a linear axis would flatten everything
below rho=0.9 into one indistinguishable line.
