"""Storyflow power source: the budgeted task bus.

Every moving part of a run (inbox scan, per-SAR resolution, ledger save,
packet assembly) is submitted to one of three buses. The bus executes at most
`budget` tasks per tick in priority order, retries failures with exponential
backoff, and never lets one failing task spin or starve the others. This is
what keeps story capture from competing with the bridge, monitor, and other
already-running workflows: integration traffic is capped, debounced, and
isolated to its own loop.
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Callable, Dict, List

BUS_PRIORITY = ("critical", "integration", "maintenance")
BUS_DISPLAY = {
    "critical": "canon integration",
    "integration": "unplaced placement / links",
    "maintenance": "cleanup and compaction",
}


@dataclass
class Task:
    name: str
    bus: str
    fn: Callable[[], object]
    attempts: int = 0
    next_ready: float = 0.0
    last_error: str = ""

    @property
    def sort_key(self):
        return (BUS_PRIORITY.index(self.bus), self.next_ready, self.name)


class BusError(RuntimeError):
    pass


class PowerBus:
    """Single power source for all storyflow traffic."""

    def __init__(self, budget: int = 5, backoff_base: float = 1.0,
                 max_attempts: int = 5, clock: Callable[[], float] = time.monotonic):
        if budget < 1:
            raise ValueError("budget must be at least 1")
        self.budget = budget
        self.backoff_base = backoff_base
        self.max_attempts = max_attempts
        self.clock = clock
        self._tasks: List[Task] = []

    def submit(self, name: str, bus: str, fn: Callable[[], object]) -> Task:
        if bus not in BUS_PRIORITY:
            raise BusError(f"unknown bus {bus!r}; expected one of {BUS_PRIORITY}")
        task = Task(name=name, bus=bus, fn=fn)
        self._tasks.append(task)
        return task

    def tick(self) -> Dict[str, int]:
        """Run up to `budget` ready tasks, highest priority first.

        Returns counters: run, succeeded, failed, deferred, exhausted.
        A task that throws is rescheduled with exponential backoff; the tick
        moves on instead of retrying in place, so one bad record cannot block
        the bus or leak into another workflow's time slice.
        """
        now = self.clock()
        counters = {"run": 0, "succeeded": 0, "failed": 0,
                    "deferred": 0, "exhausted": 0}
        ready = sorted(
            (t for t in self._tasks if t.next_ready <= now),
            key=lambda t: t.sort_key,
        )
        for task in ready[: self.budget]:
            counters["run"] += 1
            try:
                task.fn()
                counters["succeeded"] += 1
                self._tasks.remove(task)
            except Exception as exc:  # noqa: BLE001 - bus must survive any task
                task.attempts += 1
                task.last_error = str(exc)
                counters["failed"] += 1
                if task.attempts >= self.max_attempts:
                    counters["exhausted"] += 1
                    self._tasks.remove(task)  # parked; reported, not retried
                else:
                    task.next_ready = now + self.backoff_base * (2 ** (task.attempts - 1))
        counters["deferred"] = sum(
            1 for t in self._tasks if t.next_ready > now
        )
        return counters

    def drain(self, max_ticks: int = 100) -> Dict[str, int]:
        """Run ticks until the queues are empty or the cap is hit."""
        total = {"run": 0, "succeeded": 0, "failed": 0,
                 "deferred": 0, "exhausted": 0}
        for _ in range(max_ticks):
            if not self._tasks:
                break
            c = self.tick()
            for k in total:
                total[k] += c[k]
            if c["run"] == 0 and c["deferred"] == 0:
                break
        return total

    def pending(self) -> List[str]:
        return [t.name for t in self._tasks]
