from __future__ import annotations

from dataclasses import dataclass
from typing import Dict

import numpy as np
import pandas as pd


def atr(df: pd.DataFrame, period: int = 14) -> pd.Series:
    high_low = df["high"] - df["low"]
    high_close = (df["high"] - df["close"].shift()).abs()
    low_close = (df["low"] - df["close"].shift()).abs()
    tr = pd.concat([high_low, high_close, low_close], axis=1).max(axis=1)
    return tr.rolling(period).mean()


def rsi(series: pd.Series, period: int = 14) -> pd.Series:
    delta = series.diff()
    gain = delta.clip(lower=0)
    loss = -delta.clip(upper=0)
    avg_gain = gain.ewm(alpha=1 / period, adjust=False).mean()
    avg_loss = loss.ewm(alpha=1 / period, adjust=False).mean()
    rs = avg_gain / avg_loss.replace(0, np.nan)
    result = 100 - (100 / (1 + rs))
    return result.fillna(50)


def ema(series: pd.Series, period: int) -> pd.Series:
    return series.ewm(span=period, adjust=False).mean()


def vwap(df: pd.DataFrame, window: int = 20) -> pd.Series:
    typical_price = (df["high"] + df["low"] + df["close"]) / 3
    volume = df.get("volume", pd.Series(1, index=df.index))
    cum_tp_vol = (typical_price * volume).rolling(window).sum()
    cum_vol = volume.rolling(window).sum().replace(0, np.nan)
    return (cum_tp_vol / cum_vol).fillna(method="bfill")


def regime_flags(df: pd.DataFrame, atr_period: int = 14) -> pd.DataFrame:
    out = df.copy()
    out["atr"] = atr(out, atr_period)
    out["atr_pct"] = out["atr"] / out["close"]
    atr_pct = out["atr_pct"].rolling(200, min_periods=50).mean()
    med = atr_pct.median()
    std = atr_pct.std()
    calm_level = med
    high_level = med + std
    out["regime"] = "normal"
    out.loc[out["atr_pct"] <= calm_level, "regime"] = "calm"
    out.loc[out["atr_pct"] >= high_level, "regime"] = "high"
    return out


@dataclass
class MultiTimeframeData:
    base: pd.DataFrame
    higher: Dict[str, pd.DataFrame]


def resample_timeframes(df: pd.DataFrame, targets: Dict[str, str]) -> Dict[str, pd.DataFrame]:
    out = {}
    for name, rule in targets.items():
        sampled = df.resample(rule, on="time").agg({
            "open": "first",
            "high": "max",
            "low": "min",
            "close": "last",
            "volume": "sum",
        }).dropna()
        out[name] = sampled.reset_index()
    return out
