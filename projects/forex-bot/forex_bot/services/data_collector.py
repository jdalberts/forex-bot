"""Data collector service skeleton.

Responsible for:
- Connecting to the primary broker feed (Oanda streaming/practice for now).
- Falling back to Alpha Vantage / Yahoo snapshots if the primary feed fails or goes stale.
- Capturing spreads/latency metrics for monitoring and alerts.
- Publishing normalized quotes to Redis (future) and persisting OHLC bars.
- Pulling news/calendar data to inform blackout windows.

NOTE: This is a scaffold. Actual networking/streaming hooks will be implemented once we plug in credentials.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Optional

import os
import requests

from forex_bot import config
from .ig_client import IGRestClient


@dataclass
class Quote:
    symbol: str
    bid: float
    ask: float
    time: datetime
    source: str


class DataCollector:
    def __init__(self, fxcm_token: Optional[str] = None, ig_key: Optional[str] = None, alpha_vantage_key: Optional[str] = None) -> None:
        self.fxcm_token = fxcm_token or os.getenv("FXCM_API_TOKEN")
        self.ig_key = ig_key or os.getenv("IG_API_KEY")
        self.alpha_key = alpha_vantage_key or os.getenv("ALPHAVANTAGE_API_KEY")
        self.session = requests.Session()
        self.ig_client = IGRestClient(api_key=self.ig_key) if self.ig_key else None
        self.ig_status = {"ok": False, "message": "IG feed idle"}

    # --- Primary feeds --------------------------------------------------

    def fetch_fxcm_price(self, symbol: str) -> Optional[Quote]:
        """Placeholder for FXCM pricing REST/streaming."""
        if not self.fxcm_token:
            return None
        # TODO: integrate fxcmpy or REST polling here.
        return None

    def fetch_ig_price(self, symbol: str) -> Optional[Quote]:
        if not self.ig_client or not self.ig_client.ready:
            self.ig_status = {"ok": False, "message": "IG credentials missing"}
            return None
        epic = config.IG_EPICS.get(symbol)
        if not epic:
            self.ig_status = {"ok": False, "message": f"No IG epic mapping for {symbol}"}
            return None
        try:
            prices = self.ig_client.get_price(epic)
        except Exception as exc:
            self.ig_status = {"ok": False, "message": f"IG error: {exc}"}
            return None
        if not prices:
            self.ig_status = {"ok": False, "message": self.ig_client.last_error or "IG price unavailable"}
            return None
        quote = Quote(symbol=symbol, bid=prices["bid"], ask=prices["ask"], time=prices["time"], source="ig")
        self.ig_status = {"ok": True, "message": f"Last IG quote {quote.time:%Y-%m-%d %H:%M:%S}"}
        return quote

    def fetch_alpha_vantage_price(self, symbol: str) -> Optional[Quote]:
        if not self.alpha_key:
            return None
        url = "https://www.alphavantage.co/query"
        params = {
            "function": "CURRENCY_EXCHANGE_RATE",
            "from_currency": symbol[:3],
            "to_currency": symbol[3:],
            "apikey": self.alpha_key,
        }
        resp = self.session.get(url, params=params, timeout=10)
        if not resp.ok:
            return None
        payload = resp.json().get("Realtime Currency Exchange Rate", {})
        try:
            bid = float(payload["5. Exchange Rate"])
        except (KeyError, ValueError, TypeError):
            return None
        timestamp = payload.get("6. Last Refreshed")
        time = datetime.fromisoformat(timestamp) if timestamp else datetime.now(timezone.utc).replace(tzinfo=None)
        return Quote(symbol=symbol, bid=bid, ask=bid, time=time, source="alpha_vantage")

    def fetch_yahoo_snapshot(self, ticker: str) -> Optional[Quote]:
        url = f"https://query1.finance.yahoo.com/v7/finance/quote?symbols={ticker}"
        resp = self.session.get(url, timeout=10)
        if not resp.ok:
            return None
        try:
            data = resp.json()["quoteResponse"]["result"][0]
            bid = float(data.get("bid", data.get("regularMarketPrice")))
            ask = float(data.get("ask", data.get("regularMarketPrice")))
            time = datetime.fromtimestamp(data.get("regularMarketTime", datetime.now(timezone.utc).replace(tzinfo=None).timestamp()))
        except (KeyError, IndexError, TypeError, ValueError):
            return None
        return Quote(symbol=ticker, bid=bid, ask=ask, time=time, source="yahoo")

    # --- News / calendar -----------------------------------------------

    def fetch_news_events(self) -> list[dict]:
        """Placeholder for economic calendar/news feed."""
        # TODO: integrate Finnhub/Economic Calendar and map to blackout windows.
        return []

    # --- Orchestration --------------------------------------------------

    def collect(self, symbols: list[str]) -> list[Quote]:
        quotes: list[Quote] = []
        for symbol in symbols:
            quote = self.fetch_fxcm_price(symbol)
            if quote is None:
                quote = self.fetch_ig_price(symbol)
            if quote is None:
                quote = self.fetch_alpha_vantage_price(symbol) or self.fetch_yahoo_snapshot(symbol + "=X")
            if quote:
                quotes.append(quote)
        return quotes

    def run_once(self, symbols: list[str]) -> None:
        quotes = self.collect(symbols)
        # TODO: persist to Redis/DB, emit metrics, broadcast to strategy engine.
        for quote in quotes:
            print(f"[{quote.source}] {quote.symbol} bid={quote.bid:.5f} at {quote.time.isoformat()}")


__all__ = ["DataCollector", "Quote"]
