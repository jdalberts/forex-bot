from __future__ import annotations

import os
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Dict, Optional

import pandas as pd
import requests
import yfinance as yf

from .config import OANDA_SYMBOLS, SYMBOLS


@dataclass
class Quote:
    bid: float
    ask: float
    time: datetime


class OandaClient:
    def __init__(self, account: Optional[str] = None, token: Optional[str] = None, env: str = "practice") -> None:
        self.account = account or os.getenv("OANDA_PRACTICE_ACCOUNT")
        self.token = token or os.getenv("OANDA_PRACTICE_API_TOKEN")
        self.env = env
        self.session = requests.Session()
        if not (self.account and self.token):
            self.enabled = False
        else:
            self.enabled = True
            self.session.headers.update({"Authorization": f"Bearer {self.token}"})

    @property
    def base_url(self) -> str:
        domain = "api-fxpractice.oanda.com" if self.env == "practice" else "api-fxtrade.oanda.com"
        return f"https://{domain}/v3"

    def get_price(self, symbol: str) -> Optional[Quote]:
        if not self.enabled:
            return None
        instrument = OANDA_SYMBOLS.get(symbol, symbol.replace("/", "_"))
        url = f"{self.base_url}/accounts/{self.account}/pricing"
        params = {"instruments": instrument}
        resp = self.session.get(url, params=params, timeout=10)
        if not resp.ok:
            return None
        payload = resp.json()
        prices = payload.get("prices", [])
        if not prices:
            return None
        price = prices[0]
        bids = price.get("bids", [])
        asks = price.get("asks", [])
        if not bids or not asks:
            return None
        return Quote(bid=float(bids[0]["price"]), ask=float(asks[0]["price"]), time=datetime.fromisoformat(price["time"].replace("Z", "+00:00")))


def fetch_history(symbol: str, interval: str = "1h", lookback_days: int = 400) -> pd.DataFrame:
    ticker = SYMBOLS.get(symbol, symbol)
    period = f"{lookback_days}d"
    data = yf.download(ticker, interval=interval, period=period, auto_adjust=False)
    if data.empty:
        raise RuntimeError(f"No data returned for {symbol}")
    if isinstance(data.columns, pd.MultiIndex):
        data.columns = [col[0] for col in data.columns]
    data = data.reset_index().rename(columns={
        "Datetime": "time",
        "Date": "time",
        "Open": "open",
        "High": "high",
        "Low": "low",
        "Close": "close",
        "Adj Close": "adj_close",
        "Volume": "volume",
    })
    if "volume" not in data.columns:
        data["volume"] = 0
    out = data[["time", "open", "high", "low", "close", "volume"]].copy()
    out["time"] = pd.to_datetime(out["time"])
    out = out.dropna().sort_values("time").reset_index(drop=True)
    return out


def recent_snapshot(symbols: Dict[str, str], interval: str = "1h") -> Dict[str, pd.DataFrame]:
    snapshots = {}
    for sym in symbols:
        try:
            snapshots[sym] = fetch_history(sym, interval=interval, lookback_days=10)
        except Exception:
            continue
    return snapshots

class AlphaVantageClient:
    def __init__(self, api_key: Optional[str] = None) -> None:
        self.api_key = api_key or os.getenv('ALPHAVANTAGE_API_KEY')
        self.enabled = bool(self.api_key)
        self.session = requests.Session()

    def get_price(self, symbol: str) -> Optional[Quote]:
        if not self.enabled:
            return None
        base = symbol[:3]
        quote = symbol[3:]
        params = {
            'function': 'CURRENCY_EXCHANGE_RATE',
            'from_currency': base,
            'to_currency': quote,
            'apikey': self.api_key,
        }
        resp = self.session.get('https://www.alphavantage.co/query', params=params, timeout=10)
        if not resp.ok:
            return None
        payload = resp.json().get('Realtime Currency Exchange Rate', {})
        try:
            bid = float(payload.get('5. Exchange Rate'))
        except (TypeError, ValueError):
            return None
        timestamp = payload.get('6. Last Refreshed')
        time = datetime.fromisoformat(timestamp) if timestamp else datetime.now(timezone.utc).replace(tzinfo=None)
        return Quote(bid=bid, ask=bid, time=time)

