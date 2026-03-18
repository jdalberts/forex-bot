"""Queue abstractions (placeholder until Redis/Kafka wired)."""

from __future__ import annotations

from collections import deque
from typing import Deque, Iterable

from .orchestrator import Signal


class InMemorySignalQueue:
    """Simple deque-based queue used as a stand-in for Redis/Kafka."""

    def __init__(self) -> None:
        self._queue: Deque[Signal] = deque()

    def push(self, signal: Signal) -> None:
        self._queue.append(signal)

    def pop(self) -> Signal | None:
        return self._queue.popleft() if self._queue else None

    def extend(self, signals: Iterable[Signal]) -> None:
        self._queue.extend(signals)

    def __len__(self) -> int:
        return len(self._queue)


__all__ = ["InMemorySignalQueue"]
