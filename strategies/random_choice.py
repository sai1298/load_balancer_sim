"""Uniform random routing.

Included as a reference point rather than a serious contender: it shows how much
of any improvement is due to *actual load awareness* versus merely breaking the
lockstep pattern of round-robin. Uses its own RNG stream so it cannot perturb
the arrival process.
"""

import numpy as np


class RandomChoice:
    name = "random"

    def __init__(self, n_workers: int, seed: int = 7):
        self.n = n_workers
        self.rng = np.random.default_rng(seed)

    def select(self, workers, cost, now):
        return int(self.rng.integers(0, self.n))

    def on_complete(self, wid, latency, now):
        pass
