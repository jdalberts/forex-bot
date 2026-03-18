# ATR-Regime Forex Bot (Demo)

This Streamlit app demonstrates a multi-strategy FX bot that aims for small, consistent wins on the six most-traded majors. It runs entirely in paper/demo mode, pulling historical data from Yahoo Finance and optionally live quotes from an Oanda practice account.

## Features

- **Session-based trade cycles** – user picks a session length (e.g., 45/60/90 minutes) and trade cap per strategy; the bot idles outside that window.
- **ATR volatility filter** – classifies the market into calm/normal/high regimes and toggles strategies accordingly.
- **Three strategy modules**
  1. *Mean reversion scalper* (calm regimes, VWAP/EMA bands + RSI)
  2. *Breakout continuation* (high volatility, session box breakout)
  3. *Swing/carry bias* (4H/D1 bias for context + optional carry filter)
- **Risk layer** – ATR-sized stops/targets, % risk per trade, daily max loss guard, per-strategy trade caps.
- **Dashboard** – Streamlit UI showing six majors, current regimes, recent paper trades, equity curve, and configuration knobs.
- **Data adapters** – historical ingestion via `yfinance`; live quote placeholder for Oanda practice (account ID + API token go in `.env`).

## Project layout

```
projects/forex-bot/
├─ README.md
├─ requirements.txt
├─ .env.example
├─ streamlit_app.py        # Streamlit entry point
└─ forex_bot/
   ├─ config.py            # constants, symbols, defaults
   ├─ data.py              # Yahoo/Oanda data helpers
   ├─ features.py          # ATR, RSI, multi-timeframe utilities
   ├─ strategies.py        # Strategy classes (MR, breakout, swing)
   └─ engine.py            # Trade dataclass + StrategyEngine
```

## Quick start

```bash
cd projects/forex-bot
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env        # add OANDA_PRACTICE_ACCOUNT + TOKEN if you have them
streamlit run streamlit_app.py
```

Without Oanda credentials the app falls back to historical data snapshots. Live quote streaming kicks in automatically once the env vars are present.

## Next steps

- Hook the paper engine to Oanda practice REST for real-time quotes/fills.
- Add walk-forward backtests per strategy + parameter tuning.
- Export trade logs to CSV/Parquet for external analysis.
- Integrate notifications (email/Slack) for new demo trades.

This is a demo/sandbox only—no broker orders are executed. Use at your own risk.

## Additional docs
- `docs/architecture.md` – production architecture plan
- `docs/risk_compliance.md` – risk & compliance checklist
- `docs/test_plan.md` – testing strategy
- `forex_bot/services/data_collector.py` – data collector scaffold
- `forex_bot/services/orchestrator.py` – risk/orchestration scaffold

## Environment

Create a `.env` based on `.env.example` and populate broker keys (FXCM, IG, Alpha Vantage, etc.). IG access requires `IG_API_KEY`, `IG_IDENTIFIER`, and `IG_PASSWORD` for the REST session plus the optional `IG_ACCOUNT_ID` for future trade routing.
