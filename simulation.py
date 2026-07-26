"""Discrete-event simulation of request routing across a pool of simulated
inference accelerators.

**This is a simulation, not real hardware.** "Accelerator" here means a queue
plus a service-time distribution. No GPU is involved and no model is executed.
What is being measured is the behaviour of the *scheduling policies* under a
controlled arrival process -- which is a real, testable systems question, and is
exactly why a simulator is the right tool: every policy sees a byte-identical
request stream, which is impossible to arrange on real hardware.

Model
-----
Arrivals      Poisson process, rate lambda (exponential inter-arrival times).
Request cost  Lognormal multiplier on the base service time, modelling the fact
              that inference latency varies with sequence length.
Workers       N independent single-server queues (simpy.Resource capacity 1),
              FIFO within a worker.
Routing       A policy chooses the destination worker **at arrival time** and
              the request is then committed to that worker's queue. This is
              the realistic constraint -- no work stealing, no re-routing -- and
              it is what makes the policy choice actually matter.
Queue cap     Optional. A request arriving at a full queue is dropped, which is
              how the simulation exhibits saturation rather than unbounded
              latency growth.
"""

from __future__ import annotations

import numpy as np
import simpy

BASE_SERVICE_S = 0.050        # 50 ms nominal inference time per request
COST_SIGMA = 0.50             # lognormal sigma for the per-request cost factor
QUEUE_CAP = 64                # per-worker queue cap; None disables dropping


class Worker:
    """One simulated accelerator: a single-server FIFO queue."""

    def __init__(self, env: simpy.Environment, wid: int, speed: float = 1.0):
        self.env = env
        self.wid = wid
        self.speed = speed          # >1 = faster than nominal
        self.resource = simpy.Resource(env, capacity=1)
        self.busy_time = 0.0
        self.completed = 0
        self.queue_len = 0          # requests queued OR in service

    def service_time(self, cost: float) -> float:
        return BASE_SERVICE_S * cost / self.speed


class Metrics:
    def __init__(self):
        self.latency: list[float] = []      # end-to-end: arrival -> completion
        self.wait: list[float] = []         # queueing delay only
        self.service: list[float] = []
        self.assigned: list[int] = []
        self.dropped = 0
        self.submitted = 0


def request_process(env, worker: Worker, cost: float, t_arrive: float,
                    metrics: Metrics, policy):
    """Lifecycle of one request on its assigned worker."""
    worker.queue_len += 1
    with worker.resource.request() as req:
        yield req
        t_start = env.now
        st = worker.service_time(cost)
        worker.busy_time += st
        yield env.timeout(st)

    worker.queue_len -= 1
    worker.completed += 1
    t_done = env.now

    latency = t_done - t_arrive
    metrics.latency.append(latency)
    metrics.wait.append(t_start - t_arrive)
    metrics.service.append(st)
    metrics.assigned.append(worker.wid)

    # Feed the observation back to the policy. Only latency-aware uses it, but
    # every policy gets the same hook so the comparison stays symmetric.
    policy.on_complete(worker.wid, latency, env.now)


def arrival_process(env, workers: list[Worker], policy, rate: float,
                    n_requests: int, rng: np.random.Generator, metrics: Metrics):
    for _ in range(n_requests):
        yield env.timeout(rng.exponential(1.0 / rate))
        cost = float(rng.lognormal(mean=0.0, sigma=COST_SIGMA))
        t_arrive = env.now
        metrics.submitted += 1

        wid = policy.select(workers, cost, env.now)
        worker = workers[wid]

        if QUEUE_CAP is not None and worker.queue_len >= QUEUE_CAP:
            metrics.dropped += 1
            continue

        env.process(request_process(env, worker, cost, t_arrive, metrics, policy))


def run_simulation(policy_factory, *, n_workers: int = 8, rho: float = 0.8,
                   n_requests: int = 20000, seed: int = 42,
                   heterogeneous: bool = True) -> dict:
    """Run one (policy, load) configuration and return its metrics.

    `rho` is offered load as a fraction of aggregate service capacity, so
    rho=0.95 means requests arrive at 95% of the rate the pool can serve.

    The same `seed` produces the same arrival times and the same request costs
    for every policy -- the policies are compared on an identical stream.
    """
    rng = np.random.default_rng(seed)
    env = simpy.Environment()

    if heterogeneous:
        # A realistic pool is not uniform. Speeds are fixed (not random) so the
        # heterogeneity is identical across policies and load levels.
        speeds = np.array([1.0, 1.0, 1.0, 1.0, 0.7, 0.7, 1.4, 1.4])
        speeds = np.resize(speeds, n_workers)
    else:
        speeds = np.ones(n_workers)

    workers = [Worker(env, i, float(s)) for i, s in enumerate(speeds)]

    # Aggregate capacity in requests/sec. E[cost] for lognormal(0, sigma) is
    # exp(sigma^2/2), which must be accounted for or the true load would be
    # higher than the nominal rho.
    mean_cost = float(np.exp(COST_SIGMA ** 2 / 2))
    capacity = sum(s / (BASE_SERVICE_S * mean_cost) for s in speeds)
    rate = rho * capacity

    metrics = Metrics()
    policy = policy_factory(n_workers)
    env.process(arrival_process(env, workers, policy, rate, n_requests, rng, metrics))
    env.run()

    horizon = env.now if env.now > 0 else 1.0
    lat = np.array(metrics.latency)
    wait = np.array(metrics.wait)

    return {
        "policy": policy.name,
        "rho": rho,
        "n_workers": n_workers,
        "seed": seed,
        "arrival_rate_rps": rate,
        "capacity_rps": capacity,
        "submitted": metrics.submitted,
        "completed": int(lat.size),
        "dropped": metrics.dropped,
        "drop_rate_pct": 100.0 * metrics.dropped / max(metrics.submitted, 1),
        "sim_horizon_s": horizon,
        "throughput_rps": lat.size / horizon,
        "latency_p50_ms": float(np.percentile(lat, 50) * 1000) if lat.size else float("nan"),
        "latency_p95_ms": float(np.percentile(lat, 95) * 1000) if lat.size else float("nan"),
        "latency_p99_ms": float(np.percentile(lat, 99) * 1000) if lat.size else float("nan"),
        "latency_mean_ms": float(lat.mean() * 1000) if lat.size else float("nan"),
        "latency_max_ms": float(lat.max() * 1000) if lat.size else float("nan"),
        "wait_p50_ms": float(np.percentile(wait, 50) * 1000) if wait.size else float("nan"),
        "wait_p99_ms": float(np.percentile(wait, 99) * 1000) if wait.size else float("nan"),
        "utilization_mean_pct": float(np.mean([w.busy_time / horizon for w in workers]) * 100),
        "utilization_min_pct": float(np.min([w.busy_time / horizon for w in workers]) * 100),
        "utilization_max_pct": float(np.max([w.busy_time / horizon for w in workers]) * 100),
        "utilization_spread_pp": float(
            (np.max([w.busy_time / horizon for w in workers])
             - np.min([w.busy_time / horizon for w in workers])) * 100
        ),
        "per_worker_completed": [w.completed for w in workers],
        "per_worker_speed": [w.speed for w in workers],
    }
