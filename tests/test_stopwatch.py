"""The stopwatch of the cost tests measures the work alone."""

from __future__ import annotations

import gc

import pytest

from support.stopwatch import seconds


def test_the_collector_is_off_during_both_runs_and_on_again_afterwards() -> None:
    assert gc.isenabled()
    states: list[bool] = []
    seconds(lambda: states.append(gc.isenabled()))
    assert states == [False, False]
    assert gc.isenabled()


def test_the_collector_comes_back_when_the_work_raises() -> None:
    def work() -> None:
        raise ValueError("no")

    with pytest.raises(ValueError, match="no"):
        seconds(work)
    assert gc.isenabled()


def test_a_collector_that_was_off_stays_off() -> None:
    gc.disable()
    try:
        seconds(lambda: None)
        assert not gc.isenabled()
    finally:
        gc.enable()
