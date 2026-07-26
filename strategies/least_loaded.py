"""Least-loaded: route to the worker with the shortest queue.

Uses instantaneous queue length (queued + in-service). Ties are broken toward
the lowest worker index, which is deterministic and therefore reproducible.

Note what this policy can and cannot see: it knows how MANY requests are
waiting, not how expensive they are, and not how fast the worker is. On a
heterogeneous pool a short queue on a slow worker can be worse than a longer
queue on a fast one -- which is the specific gap latency-aware routing tries
to close.
"""


class LeastLoaded:
    name = "least_loaded"

    def __init__(self, n_workers: int):
        self.n = n_workers

    def select(self, workers, cost, now):
        best, best_q = 0, None
        for w in workers:
            q = w.queue_len
            if best_q is None or q < best_q:
                best, best_q = w.wid, q
        return best

    def on_complete(self, wid, latency, now):
        pass
