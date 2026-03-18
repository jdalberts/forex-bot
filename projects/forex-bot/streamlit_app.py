from __future__ import annotations

import os
from datetime import timedelta
from typing import Dict, List, Optional

import pandas as pd
import streamlit as st

from forex_bot import config
from forex_bot.data import AlphaVantageClient, OandaClient, fetch_history, recent_snapshot
from forex_bot.engine import CycleSettings, StrategyEngine
from forex_bot.services.cache import QuoteCache
from forex_bot.services.data_collector import DataCollector, Quote
from forex_bot.services.execution import ExecutionGateway
from forex_bot.services.logger import FileAuditLogger
from forex_bot.services.orchestrator import (
    CorrelationGuard,
    EquityGuard,
    Orchestrator,
    Signal,
    TradeCycleManager,
)
from datetime import datetime, timezone
from pathlib import Path
from forex_bot.features import regime_flags, resample_timeframes
from forex_bot.strategies import BreakoutStrategy, MeanReversionStrategy, StrategyContext, SwingStrategy

st.set_page_config(page_title="ATR Regime FX Bot", layout="wide")
st.title("ATR-Regime Forex Bot (Demo)")
st.caption("Paper/demo only – pulls historical Yahoo data, optional Oanda practice quotes")




def load_env() -> None:
    env_path = Path(".env")
    if not env_path.exists():
        return
    for raw_line in env_path.read_text().splitlines():
        line = raw_line.strip()
        if not line or line.startswith('#') or '=' not in line:
            continue
        key, value = line.split('=', 1)
        os.environ.setdefault(key.strip(), value.strip())

load_env()
ig_ready = all([os.getenv("IG_API_KEY"), os.getenv("IG_IDENTIFIER"), os.getenv("IG_PASSWORD")])
fxcm_ready = bool(os.getenv("FXCM_API_TOKEN"))
alpha_ready = bool(os.getenv("ALPHAVANTAGE_API_KEY"))

quote_cache = QuoteCache()

@st.cache_data(show_spinner=True)
def load_history(
    symbols: List[str],
    interval: str = "1h",
    lookback: int = 400,
    use_ig_cache: bool = False,
    cache_version: float = 0.0,
) -> Dict[str, pd.DataFrame]:
    data = {}
    for sym in symbols:
        df = None
        if use_ig_cache:
            df = quote_cache.load(sym, interval, lookback)
        if df is None:
            df = fetch_history(sym, interval=interval, lookback_days=lookback)
        data[sym] = regime_flags(df)
    return data

symbols = list(config.SYMBOLS.keys())
interval = st.sidebar.selectbox("Base interval", ["1h", "4h"], index=0)

oanda_client = OandaClient()
alpha_client = AlphaVantageClient()
collector = DataCollector()
source_choice = st.sidebar.selectbox('Live data source', ['Yahoo only', 'Oanda Practice', 'Alpha Vantage', 'IG Demo'])
if source_choice == 'Oanda Practice':
    if oanda_client.enabled:
        st.sidebar.success('Oanda practice ready for live quotes.')
    else:
        st.sidebar.warning('Oanda credentials missing; falling back to Yahoo until you add them.')
        source_choice = 'Yahoo only'
elif source_choice == 'Alpha Vantage':
    if alpha_client.enabled:
        st.sidebar.success('Alpha Vantage key detected.')
    else:
        st.sidebar.warning('Set ALPHAVANTAGE_API_KEY or choose another source.')
        source_choice = 'Yahoo only'
elif source_choice == 'IG Demo':
    if ig_ready:
        st.sidebar.success('IG credentials detected; fetching demo quotes via REST stub.')
    else:
        st.sidebar.warning('IG creds missing (need IG_API_KEY + IG_IDENTIFIER + IG_PASSWORD). Falling back to Yahoo.')
        source_choice = 'Yahoo only'
else:
    st.sidebar.info('Using Yahoo Finance snapshots only.')


live_quotes: Dict[str, Optional[Quote]] = {sym: None for sym in symbols}
if source_choice == 'IG Demo' and ig_ready:
    for sym in symbols:
        live_quotes[sym] = collector.fetch_ig_price(sym)

st.sidebar.caption(f"Credentials — FXCM: {'ready' if fxcm_ready else 'missing'} | IG: {'ready' if ig_ready else 'missing'} | Alpha: {'ready' if alpha_ready else 'missing'}")

if source_choice == 'IG Demo' and ig_ready:
    st.sidebar.caption(f"IG feed status: {collector.ig_status.get('message')}")

use_ig_cache = source_choice == 'IG Demo' and ig_ready
cache_version = quote_cache.version() if use_ig_cache else 0.0
data_map = load_history(symbols, interval=interval, use_ig_cache=use_ig_cache, cache_version=cache_version)
regime_counts: Dict[str, int] = {}
for df in data_map.values():
    regime = df.iloc[-1]["regime"]
    regime_counts[regime] = regime_counts.get(regime, 0) + 1
top_regime = max(regime_counts, key=regime_counts.get) if regime_counts else 'unknown'
news_blackout = False  # placeholder until calendar feed integrated
carry_bias = 'pending (rate data needed)'

ig_diag_latest = None

if use_ig_cache:
    cache_count, cache_ts = quote_cache.metadata(symbols[0])
    cache_label = cache_ts.strftime('%Y-%m-%d %H:%M') if cache_ts else 'n/a'
    st.sidebar.caption(f'IG cache ({symbols[0]}): {cache_count} pts, last {cache_label} UTC')

st.sidebar.subheader("Session & risk")
session_choice = st.sidebar.selectbox("Session preset", list(config.SESSION_PRESETS.keys()) + ["Custom"])
custom_minutes = config.DEFAULT_CYCLE_MINUTES
if session_choice == "Custom":
    custom_minutes = st.sidebar.number_input("Session length (minutes)", min_value=15, max_value=180, value=config.DEFAULT_CYCLE_MINUTES, step=5)
    cycle_duration = timedelta(minutes=custom_minutes)
else:
    cycle_duration = config.SESSION_PRESETS[session_choice]
session_label = session_choice if session_choice != "Custom" else f"Custom ({int(custom_minutes)}m)"
max_trades = st.sidebar.number_input("Max trades per strategy", min_value=1, max_value=5, value=config.DEFAULT_MAX_TRADES_PER_STRATEGY)
risk_per_trade = st.sidebar.number_input("Risk per trade (%)", min_value=0.1, max_value=2.0, value=config.DEFAULT_RISK_PER_TRADE * 100, step=0.1) / 100
initial_balance = st.sidebar.number_input("Initial balance", min_value=1000.0, max_value=100000.0, value=config.DEFAULT_INITIAL_BALANCE, step=1000.0)

st.sidebar.subheader("Risk controls")
soft_dd = st.sidebar.number_input("Soft drawdown (%)", min_value=0.5, max_value=10.0, value=2.0, step=0.5) / 100
hard_dd = st.sidebar.number_input("Hard drawdown (%)", min_value=1.0, max_value=20.0, value=4.0, step=0.5) / 100
corr_limit = st.sidebar.number_input("Max correlated positions", min_value=1, max_value=3, value=1)

st.sidebar.subheader("Strategies")
mr_enabled = st.sidebar.checkbox("Mean reversion", value=True)
breakout_enabled = st.sidebar.checkbox("Breakout", value=True)
swing_enabled = st.sidebar.checkbox("Swing", value=True)

strategies = {}
if mr_enabled:
    strategies["mean_reversion"] = MeanReversionStrategy(risk_fraction=config.DEFAULT_STRATEGIES["mean_reversion"].risk_fraction)
if breakout_enabled:
    strategies["breakout"] = BreakoutStrategy(risk_fraction=config.DEFAULT_STRATEGIES["breakout"].risk_fraction)
if swing_enabled:
    strategies["swing"] = SwingStrategy(risk_fraction=config.DEFAULT_STRATEGIES["swing"].risk_fraction)

if not strategies:
    st.warning('Enable at least one strategy to run the bot.')
    st.stop()

cycle_manager = TradeCycleManager(cycle_duration, max_trades)
equity_guard = EquityGuard(initial_balance, soft_dd, hard_dd)
correlation_guard = CorrelationGuard(max_positions_per_group=corr_limit)
exec_logger = FileAuditLogger()
execution_gateway = ExecutionGateway(audit_logger=exec_logger)
orchestrator = Orchestrator(cycle_manager, equity_guard, correlation_guard, execution=execution_gateway)

engine = StrategyEngine(strategies, initial_balance=initial_balance, risk_per_trade=risk_per_trade)
cycle_settings = CycleSettings(duration=cycle_duration, max_trades_per_strategy=max_trades)


overview_tab, signals_tab, backtest_tab = st.tabs(["Overview", "Signals", "Backtest / Trades"])

with overview_tab:
    st.markdown("#### Market overview")
    cols = st.columns(3)
    for idx, sym in enumerate(symbols):
        df = data_map[sym]
        latest = df.iloc[-1]
        live_label = latest['regime'].upper()
        price_value = f"{latest['close']:.5f}"
        quote = None
        if source_choice == 'Oanda Practice':
            quote = oanda_client.get_price(sym)
        elif source_choice == 'Alpha Vantage':
            quote = alpha_client.get_price(sym)
        elif source_choice == 'IG Demo':
            quote = live_quotes.get(sym)
        if quote:
            price_value = f"{quote.bid:.5f}"
            live_label = f"{quote.source.upper()}"
            if quote.source == 'ig':
                quote_cache.append(quote)
                latency = (datetime.now(timezone.utc).replace(tzinfo=None) - quote.time).total_seconds()
                ig_diag_latest = {"symbol": sym, "time": quote.time, "latency": latency}
        col = cols[idx % 3]
        col.metric(label=f"{sym} price", value=price_value, delta=live_label)

    st.markdown("#### Risk snapshot")
    risk_cols = st.columns(3)
    risk_cols[0].metric('Cycle length', f"{cycle_duration.total_seconds() / 60:.0f} min")
    risk_cols[1].metric('Soft DD', f"{soft_dd*100:.1f}%")
    risk_cols[2].metric('Hard DD', f"{hard_dd*100:.1f}%")
    st.caption('Max correlated positions: %d | Trades per strategy per cycle: %d' % (corr_limit, max_trades))

    if source_choice == 'IG Demo' and ig_diag_latest:
        diag_cols = st.columns(2)
        diag_cols[0].metric('IG last quote', ig_diag_latest['time'].strftime('%Y-%m-%d %H:%M:%S'))
        diag_cols[1].metric('IG latency (s)', f"{ig_diag_latest['latency']:.2f}")

    st.markdown("#### Bias board")
    bias_cols = st.columns(3)
    bias_cols[0].metric('Volatility regime', top_regime.capitalize(), f"{regime_counts.get(top_regime, 0)} pairs")
    bias_cols[1].metric('Session focus', session_label)
    bias_cols[2].metric('News blackout', "Active" if news_blackout else "None", "pending feed")
    st.info(f"Carry bias: {carry_bias}")

    st.markdown("#### Go live (demo)")
    st.write(
        "Add your broker credentials (FXCM primary, IG fallback) to `.env`, restart Streamlit, and the dashboard will start pulling real-time quotes while still logging trades in paper mode."
    )

with signals_tab:
    st.markdown("#### Latest signals")
    signal_cols = st.columns(3)
    for idx, sym in enumerate(symbols):
        df = data_map[sym]
        higher = resample_timeframes(df, {"4h": "4h", "1d": "1d"})
        ctx = StrategyContext(symbol=sym, data=df, higher=higher, regime=df.iloc[-1]["regime"])
        signals = []
        for name, strat in strategies.items():
            signal = strat.generate(ctx)
            if signal:
                signals.append(signal)
        col = signal_cols[idx % 3]
        if not signals:
            col.write(f"**{sym}** — no setups")
            continue
        with col.expander(f"{sym} setups", expanded=False):
            for sig in signals:
                preview = Signal(
                    symbol=sym,
                    direction=sig.direction,
                    entry=sig.entry,
                    stop=sig.stop,
                    target=sig.target,
                    strategy=sig.strategy,
                    timestamp=datetime.now(timezone.utc).replace(tzinfo=None),
                )
                allowed = orchestrator.evaluate(preview)
                status = '✅ within limits' if allowed else '⛔ blocked by risk layer'
                st.write(
                    f"{sig.strategy}: {sig.direction.upper()} @ {sig.entry:.5f} (stop {sig.stop:.5f}, target {sig.target:.5f}) — {status}"
                )

with backtest_tab:
    st.markdown("#### Session backtest")
    if st.button("Run session backtest", type="primary"):
        all_trades: List[pd.DataFrame] = []
        for sym in symbols:
            df = data_map[sym]
            higher = resample_timeframes(df, {"4h": "4h", "1d": "1d"})
            trades = engine.run_backtest(sym, df, higher, cycle_settings)
            if trades:
                all_trades.append(pd.DataFrame([t.__dict__ for t in trades]))
        if all_trades:
            trades_df = pd.concat(all_trades, ignore_index=True)
            trades_df.sort_values("exit_time", inplace=True)
            trades_df["equity"] = initial_balance + trades_df["pnl"].cumsum()
            st.success(f"Generated {len(trades_df)} trades across {len(symbols)} pairs")
            wins = int((trades_df["pnl"] > 0).sum())
            total = len(trades_df)
            win_rate = (wins / total * 100) if total else 0.0
            avg_r = trades_df["risk_r"].mean(skipna=True) if "risk_r" in trades_df else 0.0
            gross_profit = trades_df[trades_df["pnl"] > 0]["pnl"].sum()
            gross_loss = trades_df[trades_df["pnl"] < 0]["pnl"].sum()
            if gross_loss:
                profit_factor = gross_profit / abs(gross_loss) if gross_loss else 0.0
            else:
                profit_factor = float('inf') if gross_profit > 0 else 0.0
            stat_cols = st.columns(3)
            stat_cols[0].metric("Win rate", f"{win_rate:.1f}%", f"{wins}/{total} trades")
            stat_cols[1].metric("Avg R", f"{avg_r:.2f}")
            pf_display = "∞" if profit_factor == float('inf') else f"{profit_factor:.2f}"
            stat_cols[2].metric("Profit factor", pf_display)
            st.line_chart(trades_df.set_index("exit_time")["equity"], height=300)
            st.dataframe(trades_df[["symbol", "strategy", "direction", "entry_time", "exit_time", "pnl", "risk_r", "notes"]].tail(50), use_container_width=True)
        else:
            st.info("No trades produced with current settings. Try enabling more strategies or expanding the data window.")
