"""Duration estimators for one pool of stage observations.

``EmpiricalEstimator`` is the **baseline** (PROJECT_SCOPE.md §6.5: "start with complete
observations"): it resamples complete durations. ``KaplanMeierEstimator`` is the survival-analysis
**candidate**: it also uses right-censored observations. It is adopted only if the evaluation
shows it beats the baseline.

Both return samples of the **total** stage duration conditional on the stage having already
lasted ``elapsed`` days, so a stage in progress is never resampled from zero.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Protocol

import numpy as np
from numpy.typing import NDArray

FloatArray = NDArray[np.float64]
Sampler = Callable[[np.random.Generator, int], FloatArray]


@dataclass(frozen=True, slots=True)
class Pool:
    durations: FloatArray
    complete: NDArray[np.bool_]

    @classmethod
    def of(cls, durations: Sequence[float], complete: Sequence[bool]) -> Pool:
        return cls(np.asarray(durations, dtype=np.float64), np.asarray(complete, dtype=np.bool_))

    @property
    def n(self) -> int:
        return int(self.durations.size)

    @property
    def n_complete(self) -> int:
        return int(self.complete.sum())


class Estimator(Protocol):
    @property
    def name(self) -> str: ...

    def sampler(self, pool: Pool, elapsed: float) -> Sampler | None:
        """A sampler of total duration given duration > elapsed, or None if the pool is not a
        defensible basis (caller then borrows from the next level)."""
        ...


@dataclass(frozen=True, slots=True)
class EmpiricalEstimator:
    """Bootstrap from complete observations; censored ones are ignored (baseline)."""

    min_samples: int = 15
    min_conditional: int = 5
    name: str = "empirical"

    def sampler(self, pool: Pool, elapsed: float) -> Sampler | None:
        done = pool.durations[pool.complete]
        if done.size < self.min_samples:
            return None
        if elapsed > 0:
            done = done[done > elapsed]
            if done.size < self.min_conditional:
                return None
        values = np.sort(done)

        def draw(rng: np.random.Generator, n: int) -> FloatArray:
            return rng.choice(values, size=n, replace=True)

        return draw


def kaplan_meier(
    durations: FloatArray, complete: NDArray[np.bool_]
) -> tuple[FloatArray, FloatArray]:
    """Event times and survival S(t) just after each event time."""
    times = np.unique(durations[complete])
    if times.size == 0:
        return times, times
    order = np.sort(durations)
    at_risk = order.size - np.searchsorted(order, times, side="left")
    done = np.sort(durations[complete])
    events = np.searchsorted(done, times, side="right") - np.searchsorted(done, times, side="left")
    survival = np.cumprod(1.0 - events / at_risk)
    return times, survival


@dataclass(frozen=True, slots=True)
class KaplanMeierEstimator:
    """Inverse-transform sampling from the Kaplan-Meier curve (uses censored observations)."""

    min_samples: int = 15
    min_events: int = 10
    max_unresolved_tail: float = 0.10
    name: str = "kaplan_meier"

    def sampler(self, pool: Pool, elapsed: float) -> Sampler | None:
        if pool.n < self.min_samples or pool.n_complete < self.min_events:
            return None
        times, surv = kaplan_meier(pool.durations, pool.complete)
        # S(elapsed): survival just after the last event time <= elapsed.
        idx = int(np.searchsorted(times, elapsed, side="right")) - 1
        s_elapsed = 1.0 if idx < 0 else float(surv[idx])
        if s_elapsed <= 0:
            return None
        cond_times = times[idx + 1 :]
        cond_surv = surv[idx + 1 :] / s_elapsed
        if cond_times.size == 0:
            return None
        # The curve must resolve most of the conditional mass; heavy censoring -> borrow.
        if float(cond_surv[-1]) > self.max_unresolved_tail:
            return None
        cdf = 1.0 - cond_surv

        def draw(rng: np.random.Generator, n: int) -> FloatArray:
            u = rng.random(n)
            pos = np.searchsorted(cdf, u, side="left")
            pos = np.minimum(pos, cond_times.size - 1)  # unresolved tail -> last event time
            return cond_times[pos]

        return draw


ESTIMATORS: dict[str, Estimator] = {
    "empirical": EmpiricalEstimator(),
    "kaplan_meier": KaplanMeierEstimator(),
}
