# Test Plan

## 1. Unit Tests
- **Indicators:** ATR, RSI, VWAP, carry bias calculator, news blackout logic.
- **Strategies:** Mean reversion, breakout, swing, session scalper (once added) – verify signals given synthetic data.
- **Risk controls:** Trade-cycle manager, equity guard, correlation guard, spread filter.

## 2. Integration Tests
| Test | Description |
|------|-------------|
| Data redundancy | Simulate primary feed outage; ensure fallback activates and stale-data alerts fire. |
| News blackout | Mock high-impact news event; verify strategies disable trading. |
| Execution retries | Force broker API failures; confirm retries + kill switch. |
| Risk throttle | Feed losing streak data to confirm equity guard halves risk and halts after hard drawdown. |
| Correlation guard | Open trades on correlated pairs and confirm new trades are rejected once threshold reached. |

## 3. Backtesting & Walk-Forward
- **Historical windows:** run 24–36 months per pair; evaluate per-strategy expectancy and drawdown.
- **Walk-forward:** periodic retraining or parameter validation every quarter.
- **Monte Carlo:** randomize trade order to stress risk controls.

## 4. Regression Suite
- After every code change, run automated pipeline: unit + integration + sample backtest.
- Use snapshot baselines for PnL curves to detect drift.

## 5. Manual QA (Tester Bot)
- Verify dashboard renders new panels (bias indicators, risk metrics) on desktop + mobile.
- Simulate manual kill switch and check UI/alerts.
- Validate that alerts fire to Slack/email on configured thresholds.

## 6. Pre-Launch Checklist
- All automated tests passing.
- Manual QA sign-off recorded.
- Security review completed and critical issues resolved.
- Documentation updated (deployment guide, runbook).
