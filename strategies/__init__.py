"""Routing policies.

Every policy implements the same two-method interface so the simulator can
treat them interchangeably:

    select(workers, cost, now) -> worker index    (called at arrival)
    on_complete(wid, latency, now) -> None        (called at completion)

`on_complete` exists for every policy, not just the ones that use it, so that
no policy gets an incidental advantage from a different code path.
"""

from .latency_aware import LatencyAware
from .least_loaded import LeastLoaded
from .random_choice import RandomChoice
from .round_robin import RoundRobin

ALL_POLICIES = {
    "round_robin": RoundRobin,
    "random": RandomChoice,
    "least_loaded": LeastLoaded,
    "latency_aware": LatencyAware,
}

__all__ = ["RoundRobin", "RandomChoice", "LeastLoaded", "LatencyAware", "ALL_POLICIES"]
