from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Optional

import pandas as pd

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .data_collector import Quote


class QuoteCache:
    def __init__(self, root: str = "data/ig_cache") -> None:
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)

    def _path(self, symbol: str) -> Path:
        return self.root / f"{symbol}.csv"

    def append(self, quote: "Quote") -> None:
        path = self._path(quote.symbol)
        with path.open("a", encoding="utf-8") as handle:
            handle.write(f"{quote.time.isoformat()},{quote.bid}\n")

    def load(self, symbol: str, interval: str, lookback: int) -> Optional[pd.DataFrame]:
        path = self._path(symbol)
        if not path.exists():
            return None
        df = pd.read_csv(path, names=["time", "price"], parse_dates=["time"])
        if df.empty:
            return None
        df = df.set_index("time").sort_index()
        freq = interval.upper()
        ohlc = df["price"].resample(freq).ohlc()
        valid = ohlc.dropna()
        if valid.empty:
            sample = df.tail(lookback).reset_index().rename(columns={"price": "close"})
            sample["open"] = sample["close"]
            sample["high"] = sample["close"]
            sample["low"] = sample["close"]
            sample["volume"] = 0
            sample["time"] = sample["time"].dt.floor(freq)
            cols = ["time", "open", "high", "low", "close", "volume"]
            return sample[cols]
        valid = valid.tail(lookback).reset_index()
        valid["volume"] = 0
        valid.rename(columns={"open": "open", "high": "high", "low": "low", "close": "close"}, inplace=True)
        valid.rename(columns={"time": "time"}, inplace=True)
        return valid[["time", "open", "high", "low", "close", "volume"]]

    def version(self) -> float:
        mtimes = [p.stat().st_mtime for p in self.root.glob("*.csv")]
        return max(mtimes) if mtimes else 0.0

    def metadata(self, symbol: str) -> tuple[int, Optional[datetime]]:
        path = self._path(symbol)
        if not path.exists():
            return 0, None
        count = 0
        last_line = None
        with path.open("r", encoding="utf-8") as handle:
            for line in handle:
                count += 1
                last_line = line.strip()
        ts = None
        if last_line:
            try:
                ts = datetime.fromisoformat(last_line.split(",")[0])
            except ValueError:
                ts = None
        return count, ts


__all__ = ["QuoteCache"]
