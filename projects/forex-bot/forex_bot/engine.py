from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Dict, List, Optional

import pandas as pd

from .config import DEFAULT_DAILY_MAX_LOSS, DEFAULT_INITIAL_BALANCE, DEFAULT_MAX_TRADES_PER_STRATEGY, DEFAULT_RISK_PER_TRADE
from .strategies import BaseStrategy, StrategyContext, TradeSignal


@dataclass
class Trade:
    symbol: str
    strategy: str
    direction: str
    entry_time: datetime
    exit_time: datetime
    entry_price: float
    exit_price: float
    stop_loss: float
    take_profit: float
    lot_size: float
    pnl: float
    risk_r: float
    regime: str
    notes: str = ""


@dataclass
class CycleSettings:
    duration: timedelta
    max_trades_per_strategy: int


@dataclass
class CycleState:
    start_time: Optional[datetime] = None
    trades_taken: Dict[str, int] = field(default_factory=dict)

    def reset(self, strategies: List[str], start_time: datetime) -> None:
        self.start_time = start_time
        self.trades_taken = {name: 0 for name in strategies}

    def can_trade(self, strategy: str, max_trades: int) -> bool:
        return self.trades_taken.get(strategy, 0) < max_trades

    def register_trade(self, strategy: str) -> None:
        self.trades_taken[strategy] = self.trades_taken.get(strategy, 0) + 1


class StrategyEngine:
    def __init__(
        self,
        strategies: Dict[str, BaseStrategy],
        initial_balance: float = DEFAULT_INITIAL_BALANCE,
        risk_per_trade: float = DEFAULT_RISK_PER_TRADE,
        daily_max_loss: float = DEFAULT_DAILY_MAX_LOSS,
    ) -> None:
        self.strategies = strategies
        self.initial_balance = initial_balance
        self.risk_per_trade = risk_per_trade
        self.daily_max_loss = daily_max_loss

    def run_backtest(
        self,
        symbol: str,
        df: pd.DataFrame,
        higher_timeframes: Dict[str, pd.DataFrame],
        cycle: CycleSettings,
    ) -> List[Trade]:
        balance = self.initial_balance
        trades: List[Trade] = []
        daily_loss_limit = balance * self.daily_max_loss
        session_loss = 0.0
        cycle_state = CycleState()
        strategies = list(self.strategies.keys())

        for idx in range(100, len(df) - 1):
            row = df.iloc[idx]
            now = row["time"]
            if cycle_state.start_time is None or now - cycle_state.start_time >= cycle.duration:
                cycle_state.reset(strategies, now)
            if session_loss <= -daily_loss_limit:
                break
            context = StrategyContext(
                symbol=symbol,
                data=df.iloc[: idx + 1].copy(),
                higher={name: htf[htf["time"] <= now].copy() for name, htf in higher_timeframes.items()},
                regime=row.get("regime", "normal"),
            )
            for name, strat in self.strategies.items():
                if not cycle_state.can_trade(name, cycle.max_trades_per_strategy):
                    continue
                signal = strat.generate(context)
                if signal is None:
                    continue
                trade = self._simulate_trade(signal, df.iloc[idx + 1 :], balance)
                if trade is None:
                    continue
                trades.append(trade)
                balance += trade.pnl
                session_loss += min(0.0, trade.pnl)
                cycle_state.register_trade(name)
                if session_loss <= -daily_loss_limit:
                    break
            if session_loss <= -daily_loss_limit:
                break
        return trades

    def _simulate_trade(self, signal: TradeSignal, future: pd.DataFrame, balance: float) -> Optional[Trade]:
        risk_amount = balance * self.risk_per_trade * self.strategies[signal.strategy].risk_fraction
        stop_distance = abs(signal.entry - signal.stop)
        if stop_distance <= 0:
            return None
        lot_size = max(risk_amount / stop_distance, 0.01)
        exit_price = signal.entry
        exit_time = future.iloc[-1]["time"]
        pnl = 0.0
        hit = False
        for _, bar in future.iterrows():
            high = bar["high"]
            low = bar["low"]
            if signal.direction == "long":
                if low <= signal.stop or low <= signal.stop:
                    exit_price = signal.stop
                    pnl = (exit_price - signal.entry) * lot_size
                    exit_time = bar["time"]
                    hit = True
                    break
                if high >= signal.target or high >= signal.target:
                    exit_price = signal.target
                    pnl = (exit_price - signal.entry) * lot_size
                    exit_time = bar["time"]
                    hit = True
                    break
            else:
                if high >= signal.stop or high >= signal.stop:
                    exit_price = signal.stop
                    pnl = (signal.entry - exit_price) * lot_size
                    exit_time = bar["time"]
                    hit = True
                    break
                if low <= signal.target or low <= signal.target:
                    exit_price = signal.target
                    pnl = (signal.entry - exit_price) * lot_size
                    exit_time = bar["time"]
                    hit = True
                    break
        if not hit:
            # close at last price
            last = future.iloc[-1]
            exit_price = last["close"]
            exit_time = last["time"]
            if signal.direction == "long":
                pnl = (exit_price - signal.entry) * lot_size
            else:
                pnl = (signal.entry - exit_price) * lot_size
        risk_r = pnl / (risk_amount + 1e-9)
        return Trade(
            symbol=signal.symbol,
            strategy=signal.strategy,
            direction=signal.direction,
            entry_time=future.iloc[0]["time"],
            exit_time=exit_time,
            entry_price=signal.entry,
            exit_price=exit_price,
            stop_loss=signal.stop,
            take_profit=signal.target,
            lot_size=lot_size,
            pnl=pnl,
            risk_r=risk_r,
            regime=signal.reason,
        )
