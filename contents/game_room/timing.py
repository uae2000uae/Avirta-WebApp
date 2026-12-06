"""Question clocks, shared by every game.

A question's clock starts TIMER_LEAD seconds after the question appears, so
nobody loses time to the question coming on screen. Until then the clock shows
the full time; the pages are told how long is left before it starts
(``starts_in``) and hold their countdown that long.
"""
from __future__ import annotations

import time

TIMER_LEAD = 1.0          # seconds between a question appearing and its clock starting


def clock_start(now: float | None = None) -> float:
    """The moment a clock opened now starts counting."""
    return (time.time() if now is None else now) + TIMER_LEAD


def seconds_left(limit: float, started_at: float, now: float | None = None) -> int:
    """Whole seconds left on a clock of ``limit`` seconds that starts at ``started_at``;
    the full time until it starts, never more."""
    now = time.time() if now is None else now
    return max(0, min(int(limit), int(round(limit - (now - started_at)))))


def starts_in(started_at: float, now: float | None = None) -> float:
    """Seconds until a clock starts counting (0 once it runs)."""
    now = time.time() if now is None else now
    return round(max(0.0, started_at - now), 3) if started_at else 0.0
