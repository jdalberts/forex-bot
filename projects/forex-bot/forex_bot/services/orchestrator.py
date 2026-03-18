"""Orchestration + risk layer scaffold."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Dict, List, Optional

from .execution import ExecutionGateway, OrderRequest, OrderResult


@dataclass
class Signal:
    symbol: str
    direction: str  # "long" or "short"
    entry: float
    stop: float
    target: float
    strategy: str
    timestamp: datetime
    confidence: float = 1.0


class TradeCycleManager:
    """Tracks per-strategy session cycles and trade caps."""

    def __init__(self, duration: timedelta, max_trades_per_strategy: int) -> None:
        self.duration = duration
        self.max_trades = max_trades_per_strategy
        self._cycle_start = datetime.now(timezone.utc).replace(tzinfo=None)
        self._cycle_id = self._cycle_start.isoformat()
        self._counts: Dict[str, int] = {}

    def reset_if_needed(self) -> None:
        if datetime.now(timezone.utc).replace(tzinfo=None) - self._cycle_start >= self.duration:
            self._cycle_start = datetime.now(timezone.utc).replace(tzinfo=None)
            self._cycle_id = self._cycle_start.isoformat()
            self._counts.clear()

    def can_trade(self, strategy: str) -> bool:
        self.reset_if_needed()
        return self._counts.get(strategy, 0) < self.max_trades

    def register(self, strategy: str) -> None:
        self._counts[strategy] = self._counts.get(strategy, 0) + 1

    @property
    def cycle_id(self) -> str:
        return self._cycle_id


class EquityGuard:
    """Tracks drawdowns and scales risk/halts trading."""

    def __init__(self, initial_balance: float, soft_dd: float = 0.02, hard_dd: float = 0.04) -> None:
        self.start_equity = initial_balance
        self.soft_dd = soft_dd
        self.hard_dd = hard_dd
        self.current_equity = initial_balance
        self.halted = False
        self.risk_scale: float = 1.0

    def update(self, pnl: float) -> None:
        self.current_equity += pnl
        drawdown = 1 - (self.current_equity / self.start_equity)
        if drawdown >= self.hard_dd:
            self.halted = True
            self.risk_scale = 0.0
        elif drawdown >= self.soft_dd:
            # Scale risk down linearly from 100% at soft_dd to 25% at hard_dd
            progress = (drawdown - self.soft_dd) / (self.hard_dd - self.soft_dd)
            self.risk_scale = max(0.25, 1.0 - progress * 0.75)
        else:
            self.risk_scale = 1.0

    def allow_trade(self) -> bool:
        return not self.halted


class CorrelationGuard:
    """Simple exposure tracker for correlated pairs."""

    CORRELATED_GROUPS = [
        {"EURUSD", "GBPUSD"},
        {"USDJPY", "USDCHF"},
        {"AUDUSD", "NZDUSD"},
    ]

    def __init__(self, max_positions_per_group: int = 1) -> None:
        self.max_positions_per_group = max_positions_per_group
        self.positions: Dict[str, int] = {}

    def register_position(self, symbol: str) -> None:
        self.positions[symbol] = self.positions.get(symbol, 0) + 1

    def release_position(self, symbol: str) -> None:
        if symbol in self.positions:
            self.positions[symbol] -= 1
            if self.positions[symbol] <= 0:
                del self.positions[symbol]

    def can_trade(self, symbol: str) -> bool:
        for group in self.CORRELATED_GROUPS:
            if symbol in group:
                active = sum(self.positions.get(sym, 0) for sym in group)
                if active >= self.max_positions_per_group:
                    return False
        return True


class Orchestrator:
    """Coordinates signals, risk, and execution handoff."""

    def __init__(
        self,
        cycle_manager: TradeCycleManager,
        equity_guard: EquityGuard,
        correlation_guard: CorrelationGuard,
        execution: Optional[ExecutionGateway] = None,
        default_size: float = 1.0,
    ) -> None:
        self.cycle = cycle_manager
        self.equity = equity_guard
        self.correlation = correlation_guard
        self.execution = execution
        self.default_size = default_size
        self.execution_log: List[OrderResult] = []

    def evaluate(self, signal: Signal) -> bool:
        if not self.equity.allow_trade():
            return False
        if not self.cycle.can_trade(signal.strategy):
            return False
        if not self.correlation.can_trade(signal.symbol):
            return False
        return True

    def approve(self, signal: Signal) -> bool:
        if not self.evaluate(signal):
            return False
        self.cycle.register(signal.strategy)
        self.correlation.register_position(signal.symbol)
        if self.execution:
            order = OrderRequest(
                symbol=signal.symbol,
                direction=signal.direction,
                entry=signal.entry,
                stop=signal.stop,
                target=signal.target,
                size=self.default_size,
                strategy=signal.strategy,
                cycle_id=self.cycle.cycle_id,
            )
            result = self.execution.submit_order(order)
            self.execution_log.append(result)
        print(f"Approved {signal.strategy} signal on {signal.symbol} @ {signal.entry}")
        return True

    def settle_trade(self, symbol: str, pnl: float) -> None:
        self.correlation.release_position(symbol)
        self.equity.update(pnl)


__all__ = [
    "Signal",
    "TradeCycleManager",
    "EquityGuard",
    "CorrelationGuard",
    "Orchestrator",
]
