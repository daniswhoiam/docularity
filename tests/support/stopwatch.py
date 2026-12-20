"""Processor time of a piece of work, for tests that compare two sizes of input."""

from __future__ import annotations

import gc
import time
from collections.abc import Callable


def seconds(work: Callable[[], object]) -> float:
    """The faster of two runs, with the garbage collector off.

    A collection's cost follows everything the process holds, not the work measured, so on a
    test worker that has run thousands of tests it can double one side of a ratio.
    """
    was_enabled = gc.isenabled()
    gc.disable()
    try:
        best = float("inf")
        for _ in range(2):
            started = time.process_time()
            work()
            best = min(best, time.process_time() - started)
        return best
    finally:
        if was_enabled:
            gc.enable()
