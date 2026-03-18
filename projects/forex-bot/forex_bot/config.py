from dataclasses import dataclass
from datetime import timedelta
from typing import Dict

SYMBOLS: Dict[str, str] = {
    "EURUSD": "EURUSD=X",
    "GBPUSD": "GBPUSD=X",
    "USDJPY": "JPY=X",
    "AUDUSD": "AUDUSD=X",
    "USDCAD": "CAD=X",
    "USDCHF": "CHF=X",
}

TIMEFRAMES = ["1m", "5m", "15m", "1h", "4h", "1d"]

OANDA_SYMBOLS: Dict[str, str] = {
    "EURUSD": "EUR_USD",
    "GBPUSD": "GBP_USD",
    "USDJPY": "USD_JPY",
    "AUDUSD": "AUD_USD",
    "USDCAD": "USD_CAD",
    "USDCHF": "USD_CHF",
}

IG_EPICS = {
    "EURUSD": "CS.D.EURUSD.CFD.IP",
    "GBPUSD": "CS.D.GBPUSD.CFD.IP",
    "USDJPY": "CS.D.USDJPY.CFD.IP",
    "AUDUSD": "CS.D.AUDUSD.CFD.IP",
    "USDCAD": "CS.D.USDCAD.CFD.IP",
    "USDCHF": "CS.D.USDCHF.CFD.IP",
}

DEFAULT_INITIAL_BALANCE = 10_000.0
DEFAULT_RISK_PER_TRADE = 0.005  # 0.5%
DEFAULT_DAILY_MAX_LOSS = 0.02   # 2%
DEFAULT_CYCLE_MINUTES = 60
DEFAULT_MAX_TRADES_PER_STRATEGY = 2
DEFAULT_ATR_PERIOD = 14
DEFAULT_RSI_PERIOD = 14
DEFAULT_VWAP_WINDOW = 20

@dataclass
class StrategyToggle:
    enabled: bool
    risk_fraction: float

DEFAULT_STRATEGIES = {
    "mean_reversion": StrategyToggle(True, 0.4),
    "breakout": StrategyToggle(True, 0.4),
    "swing": StrategyToggle(True, 0.2),
}

CALM_THRESHOLD_PCT = 0.0008   # ATR % of price below this => calm
HIGH_VOL_THRESHOLD_PCT = 0.0015  # above this => high volatility

SESSION_PRESETS = {
    "Asian": timedelta(minutes=30),
    "London": timedelta(minutes=60),
    "NY": timedelta(minutes=45),
    "Overlap": timedelta(minutes=90),
}
