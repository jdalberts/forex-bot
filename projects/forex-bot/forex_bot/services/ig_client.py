"""IG REST client (demo/live) for price snapshots."""

from __future__ import annotations

from datetime import datetime
from typing import Optional

import os
import requests


class IGRestClient:
    def __init__(
        self,
        api_key: Optional[str] = None,
        identifier: Optional[str] = None,
        password: Optional[str] = None,
        account_id: Optional[str] = None,
        demo: bool = True,
    ) -> None:
        self.api_key = api_key or os.getenv("IG_API_KEY")
        self.identifier = identifier or os.getenv("IG_IDENTIFIER")
        self.password = password or os.getenv("IG_PASSWORD")
        self.account_id = account_id or os.getenv("IG_ACCOUNT_ID")
        self.base_url = "https://demo-api.ig.com/gateway/deal" if demo else "https://api.ig.com/gateway/deal"
        self.session = requests.Session()
        self.cst: Optional[str] = None
        self.x_security: Optional[str] = None
        self.last_error: Optional[str] = None

    @property
    def ready(self) -> bool:
        return all([self.api_key, self.identifier, self.password])

    def authenticate(self) -> bool:
        if not self.ready:
            return False
        headers = {
            "X-IG-API-KEY": self.api_key,
            "Content-Type": "application/json",
            "Accept": "application/json",
        }
        payload = {"identifier": self.identifier, "password": self.password}
        resp = self.session.post(f"{self.base_url}/session", json=payload, headers=headers, timeout=10)
        if not resp.ok:
            self.last_error = f"Auth failed: {resp.status_code} {resp.text}"
            return False
        self.cst = resp.headers.get("CST")
        self.x_security = resp.headers.get("X-SECURITY-TOKEN")
        self.session.headers.update(
            {
                "X-IG-API-KEY": self.api_key or "",
                "CST": self.cst or "",
                "X-SECURITY-TOKEN": self.x_security or "",
                "Content-Type": "application/json",
                "Accept": "application/json",
            }
        )
        return True

    def _request(self, method: str, path: str, extra_headers: Optional[dict] = None, **kwargs):
        if not self.cst and not self.authenticate():
            return None
        url = f"{self.base_url}{path}"
        headers = extra_headers or {}
        resp = self.session.request(method, url, headers=headers or None, timeout=10, **kwargs)
        if resp.status_code == 401 and self.authenticate():
            headers = extra_headers or {}
        resp = self.session.request(method, url, headers=headers or None, timeout=10, **kwargs)
        if not resp.ok:
            return None
        return resp

    def get_price(self, epic: str) -> Optional[dict]:
        resp = self._request("GET", f"/prices/{epic}", params={"resolution": "MINUTE", "max": 1})
        if resp is None:
            return None
        data = resp.json().get("prices", [])
        if not data:
            return None
        tick = data[0]
        bid = tick.get("bid")
        ask = tick.get("ask")
        update_time = tick.get("snapshotTimeUTC") or tick.get("snapshotTime")
        try:
            ts = datetime.fromisoformat(update_time.replace("Z", "+00:00")) if update_time else datetime.utcnow()
        except ValueError:
            ts = datetime.utcnow()
        if bid is None:
            return None
        if ask is None:
            ask = bid
        return {"bid": float(bid), "ask": float(ask), "time": ts}


    def place_order(self, payload: dict) -> Optional[dict]:
        headers = {"Version": "2"}
        resp = self._request("POST", "/positions/otc", extra_headers=headers, json=payload)
        if resp is None:
            self.last_error = self.last_error or "IG request failed"
            return None
        return resp.json()

__all__ = ["IGRestClient"]
