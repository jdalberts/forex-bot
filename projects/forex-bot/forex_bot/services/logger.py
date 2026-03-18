"""Audit logging helpers."""

from __future__ import annotations

import json
from pathlib import Path
from typing import TYPE_CHECKING, Protocol

if TYPE_CHECKING:
    from .execution import OrderResult


class AuditSink(Protocol):
    def record(self, result: OrderResult) -> None: ...


class FileAuditLogger:
    def __init__(self, path: str = "logs/execution_log.jsonl") -> None:
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)

    def record(self, result: OrderResult) -> None:
        data = json.dumps(result.__dict__, default=str)
        with self.path.open("a", encoding="utf-8") as handle:
            handle.write(data + "\n")


__all__ = ["AuditSink", "FileAuditLogger"]
