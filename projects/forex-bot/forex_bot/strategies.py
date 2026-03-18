from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Optional

import pandas as pd

from .features import ema, rsi, vwap


@dataclass
class StrategyContext:
    symbol: str
    data: pd.DataFrame          # base timeframe (e.g., 15m)
    higher: Dict[str, pd.DataFrame]
    regime: str                 # calm / normal / high


@dataclass
class TradeSignal:
    symbol: str
    direction: str              # long / short
    entry: float
    stop: float
    target: float
    reason: str
    strategy: str


class BaseStrategy:
    name = "base"

    def __init__(self, risk_fraction: float = 0.33) -> None:
        self.risk_fraction = risk_fraction

    def generate(self, ctx: StrategyContext) -> Optional[TradeSignal]:
        raise NotImplementedError


class MeanReversionStrategy(BaseStrategy):
    name = "mean_reversion"

    def __init__(self, risk_fraction: float = 0.4, rsi_period: int = 14) -> None:
        super().__init__(risk_fraction)
        self.rsi_period = rsi_period

    def generate(self, ctx: StrategyContext) -> Optional[TradeSignal]:
        if ctx.regime != "calm":
            return None
        df = ctx.data.tail(50).copy()
        if df.empty:
            return None
        df["vwap"] = vwap(df)
        df["rsi"] = rsi(df["close"], self.rsi_period)
        latest = df.iloc[-1]
        if latest["rsi"] < 35 and latest["close"] < latest["vwap"]:
            entry = latest["close"]
            stop = entry - latest["atr"] * 0.8
            target = entry + latest["atr"] * 1.2
            return TradeSignal(ctx.symbol, "long", entry, stop, target, "Calm regime mean-reversion long", self.name)
        if latest["rsi"] > 65 and latest["close"] > latest["vwap"]:
            entry = latest["close"]
            stop = entry + latest["atr"] * 0.8
            target = entry - latest["atr"] * 1.2
            return TradeSignal(ctx.symbol, "short", entry, stop, target, "Calm regime mean-reversion short", self.name)
        return None


class BreakoutStrategy(BaseStrategy):
    name = "breakout"

    def __init__(self, risk_fraction: float = 0.4) -> None:
        super().__init__(risk_fraction)

    def generate(self, ctx: StrategyContext) -> Optional[TradeSignal]:
        if ctx.regime != "high":
            return None
        df = ctx.data.tail(100)
        if len(df) < 50:
            return None
        box = df.tail(12)
        box_high = box["high"].max()
        box_low = box["low"].min()
        latest = df.iloc[-1]
        range_size = box_high - box_low
        if range_size <= 0:
            return None
        if latest["close"] > box_high:
            entry = latest["close"]
            stop = box_low - latest["atr"] * 0.2
            target = entry + range_size
            return TradeSignal(ctx.symbol, "long", entry, stop, target, "Volatility breakout long", self.name)
        if latest["close"] < box_low:
            entry = latest["close"]
            stop = box_high + latest["atr"] * 0.2
            target = entry - range_size
            return TradeSignal(ctx.symbol, "short", entry, stop, target, "Volatility breakout short", self.name)
        return None


class SwingStrategy(BaseStrategy):
    name = "swing"

    def __init__(self, risk_fraction: float = 0.2) -> None:
        super().__init__(risk_fraction)

    def generate(self, ctx: StrategyContext) -> Optional[TradeSignal]:
        higher_4h = ctx.higher.get("4h")
        higher_1d = ctx.higher.get("1d")
        if higher_4h is None or higher_1d is None:
            return None
        latest_4h = higher_4h.tail(200).copy()
        latest_1d = higher_1d.tail(200).copy()
        latest_4h["ema_fast"] = ema(latest_4h["close"], 21)
        latest_4h["ema_slow"] = ema(latest_4h["close"], 55)
        latest_1d["ema_fast"] = ema(latest_1d["close"], 21)
        latest_1d["ema_slow"] = ema(latest_1d["close"], 55)
        trend_up = latest_4h.iloc[-1]["ema_fast"] > latest_4h.iloc[-1]["ema_slow"] and latest_1d.iloc[-1]["ema_fast"] > latest_1d.iloc[-1]["ema_slow"]
        trend_down = latest_4h.iloc[-1]["ema_fast"] < latest_4h.iloc[-1]["ema_slow"] and latest_1d.iloc[-1]["ema_fast"] < latest_1d.iloc[-1]["ema_slow"]
        base_latest = ctx.data.iloc[-1]
        if trend_up:
            entry = base_latest["close"]
            stop = entry - base_latest["atr"] * 1.5
            target = entry + base_latest["atr"] * 2.5
            return TradeSignal(ctx.symbol, "long", entry, stop, target, "4H + D1 aligned uptrend", self.name)
        if trend_down:
            entry = base_latest["close"]
            stop = entry + base_latest["atr"] * 1.5
            target = entry - base_latest["atr"] * 2.5
            return TradeSignal(ctx.symbol, "short", entry, stop, target, "4H + D1 aligned downtrend", self.name)
        return None
