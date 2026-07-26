"""Latency-aware: route on queue length weighted by observed per-worker speed.

Keeps an exponentially-weighted moving average (EWMA) of each worker's observed
end-to-end latency and uses it to estimate that worker's relative throughput,
then scores each worker by

    score = (queue_len + 1) * ewma_latency

i.e. an estimate of how long a request would take if sent there -- queue depth
multiplied by how slow this worker has recently been. Lowest score wins.

Two details that matter for honesty:

* **Cold start.** Before a worker has completed anything its EWMA is unset. It
  is seeded optimistically (treated as the fastest observed) so that every
  worker gets probed early rather than being starved by a pessimistic prior.
* **This uses feedback that a real load balancer would also have** -- completion
  latencies of requests it already dispatched. It does not peek at the hidden
  `speed` parameter, which would be cheating.
"""


class LatencyAware:
    name = "latency_aware"

    def __init__(self, n_workers: int, alpha: float = 0.2):
        self.n = n_workers
        self.alpha = alpha
        self.ewma: list[float | None] = [None] * n_workers

    def _est(self, wid: int) -> float:
        seen = [e for e in self.ewma if e is not None]
        if self.ewma[wid] is not None:
            return self.ewma[wid]
        return min(seen) if seen else 1.0   # optimistic cold-start prior

    def select(self, workers, cost, now):
        best, best_score = 0, None
        for w in workers:
            score = (w.queue_len + 1) * self._est(w.wid)
            if best_score is None or score < best_score:
                best, best_score = w.wid, score
        return best

    def on_complete(self, wid, latency, now):
        prev = self.ewma[wid]
        self.ewma[wid] = latency if prev is None else (
            self.alpha * latency + (1 - self.alpha) * prev
        )
