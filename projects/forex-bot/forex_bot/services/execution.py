"""Execution gateway scaffold.

Handles broker communications (order submission, status, audit logs).
For now, this is a placeholder that records intents. Once FXCM/IG credentials
are available, the REST/websocket calls can be wired in.
"""

from __future__ import annotations

from dataclasses import dataclass, asdict
from datetime import datetime, timezone
from typing import Optional

import json
import os

from forex_bot import config
from .ig_client import IGRestClient
from .logger import AuditSink


@dataclass
class OrderRequest:
    symbol: str
    direction: str  # "buy" or "sell"
    entry: float
    stop: float
    target: float
    size: float
    strategy: str
    cycle_id: str


@dataclass
class OrderResult:
    request: OrderRequest
    broker_id: Optional[str]
    status: str
    timestamp: datetime
    message: str = ""


class ExecutionGateway:
    def __init__(self, fxcm_token: Optional[str] = None, ig_key: Optional[str] = None, audit_logger: Optional[AuditSink] = None) -> None:
        self.fxcm_token = fxcm_token or os.getenv("FXCM_API_TOKEN")
        self.ig_key = ig_key or os.getenv("IG_API_KEY")
        self.audit_log: list[OrderResult] = []
        self.audit_logger = audit_logger
        self.enable_ig_live = os.getenv("IG_LIVE_TRADING", "false").lower() == "true"
        self.ig_client = IGRestClient(api_key=self.ig_key) if self.ig_key else None

    def _record(self, result: OrderResult) -> None:
        self.audit_log.append(result)
        if self.audit_logger:
            self.audit_logger.record(result)

    def _submit_ig(self, order: OrderRequest) -> OrderResult:
        epic = config.IG_EPICS.get(order.symbol)
        if not epic:
            result = OrderResult(order, None, status="error", timestamp=datetime.now(timezone.utc).replace(tzinfo=None), message="No IG epic mapping")
            self._record(result)
            return result
        payload = {
            "epic": epic,
            "direction": "BUY" if order.direction.lower() in {"buy", "long"} else "SELL",
            "size": order.size,
            "orderType": "MARKET",
            "guaranteedStop": False,
            "forceOpen": True,
            "currencyCode": order.symbol[3:],
            "stopLevel": order.stop,
            "limitLevel": order.target,
            "expiry": "-",
        }
        broker_id = None
        status = "queued"
        message = json.dumps(payload)
        if self.enable_ig_live and self.ig_client and self.ig_client.ready:
            response = self.ig_client.place_order(payload)
            if response:
                broker_id = response.get("dealReference") or response.get("dealId")
                status = response.get("status", "submitted")
                message = json.dumps(response)
            else:
                status = "error"
                message = "IG order failed"
        result = OrderResult(order, broker_id=broker_id, status=status, timestamp=datetime.now(timezone.utc).replace(tzinfo=None), message=message)
        self._record(result)
        return result

    def submit_order(self, order: OrderRequest) -> OrderResult:
        """Submit an order to the broker (prefers FXCM, then IG)."""
        if self.fxcm_token:
            result = OrderResult(order, None, status="queued", timestamp=datetime.now(timezone.utc).replace(tzinfo=None), message="FXCM integration pending")
            self._record(result)
            return result
        if self.ig_key:
            return self._submit_ig(order)
        result = OrderResult(order, None, status="rejected", timestamp=datetime.now(timezone.utc).replace(tzinfo=None), message="No broker credentials")
        self._record(result)
        return result

    def cancel_order(self, broker_id: str) -> OrderResult:
        result = OrderResult(OrderRequest("", "", 0, 0, 0, 0, "", ""), broker_id=broker_id, status="cancelled", timestamp=datetime.now(timezone.utc).replace(tzinfo=None))
        self._record(result)
        return result

    def log(self) -> list[dict]:
        return [asdict(entry) for entry in self.audit_log]


__all__ = ["OrderRequest", "OrderResult", "ExecutionGateway"]
