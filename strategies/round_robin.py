"""Round-robin: cycle through workers in fixed order.

The baseline. It is perfectly fair in *request count* and completely blind to
both queue state and worker speed -- so on a heterogeneous pool it keeps
handing the slow workers exactly as much work as the fast ones. That is the
failure mode the other policies are measured against.
"""


class RoundRobin:
    name = "round_robin"

    def __init__(self, n_workers: int):
        self.n = n_workers
        self.i = -1

    def select(self, workers, cost, now):
        self.i = (self.i + 1) % self.n
        return self.i

    def on_complete(self, wid, latency, now):
        pass
