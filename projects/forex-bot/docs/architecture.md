# Forex Bot – Production Architecture Blueprint

## Goals
- Separate concerns (data, strategy, execution, monitoring) so each piece can scale independently.
- Add redundant market-data feeds and news filters before orders go out.
- Formalize risk throttles (session caps, equity guard, correlation guard) between strategies and execution.
- Enable CI/CD, containerized deployments, and real-time monitoring.

## High-Level Diagram (textual)
```
[Brokers / Data APIs]
   |-- Oanda Practice / Live REST + streaming pricing
   |-- Alpha Vantage FX (fallback intraday data)
   |-- Yahoo Finance (historical backfill)
   |-- News/Calendar feed (Finnhub, EconomicCalendar)
        |
[Data Collector Service]
   - Normalizes quotes, timestamps, spreads
   - Health monitor (latency, stale feed detection)
   - Persists to TimescaleDB/SQLite history + Redis cache
        |
[Strategy Engine Service]
   - Multi-strategy modules (Mean Reversion, Breakout, Swing, Session Scalper)
   - Bias filters (carry, session, news blackout, ATR regimes)
   - Correlation guard + signal scoring
        |
[Risk & Orchestration Layer]
   - Session cycle manager (duration + max trades)
   - Equity curve guard (drawdown throttle)
   - Exposure manager (per pair + aggregate risk)
        |
[Execution Gateway]
   - Talks to broker API (REST + streaming orders)
   - Handles retries, partial fills, slippage estimation
   - Logs every request/response for audit
        |
[Monitoring + Dashboard]
   - Streamlit or React dashboard hitting read-only endpoints
   - Prometheus/Grafana for metrics + alerts (feed stale, drawdown, kill switch)
   - Alerting to Slack/Email when kill switch triggered or news blackout begins
```

## Components

### 1. Data Collector
- Python service (FastAPI + asyncio) pulling quotes from broker streaming API.
- Fallback job grabbing Alpha Vantage/Yahoo snapshots for resilience.
- Stores latest quotes in Redis for low-latency access; persists OHLC aggregates to SQLite/TimescaleDB.
- Emits health metrics (latency, stale seconds, spread) to Prometheus.

### 2. Strategy Engine
- Runs as a stateless worker (can scale horizontally).
- Consumes normalized data + bias signals (carry, news, session).
- Strategy modules kept in `forex_bot/strategies/` with uniform interface.
- Outputs `Signal` objects (symbol, direction, stop, target, confidence) to a queue (e.g., Redis Stream or Kafka topic).

### 3. Risk & Orchestration
- Consumes `Signal` queue, applies:
  - **Trade-cycle logic:** session length + max trades per strategy.
  - **Equity guard:** reduce/stop risk after configurable drawdown.
  - **Correlation guard:** limit simultaneous exposure to correlated pairs.
  - **Daily loss cap** and **news blackout enforcement**.
- Only approved orders move to Execution Gateway.

### 4. Execution Gateway
- Thin service wrapping broker REST API with:
  - Auth/token management, secure storage via environment secrets / Vault.
  - Retry logic with exponential backoff + kill switch after N failures.
  - Slippage/spread-aware order sizing.
  - Audit log (immutable) of all requests/responses.

### 5. Monitoring + Dashboard
- Streamlit (or React + FastAPI) consuming read-only endpoints:
  - Strategy toggles, bias status, active trades.
  - Risk dashboard (session progress, drawdown, news blackout).
  - Alert panel for feed health errors.
- Prometheus exporters for metrics; Grafana dashboards + alert rules for text/email/Slack.

### 6. CI/CD + Deployment
- Containerize each service (Docker + docker-compose/k8s for orchestration).
- GitHub Actions pipeline:
  1. Lint & unit tests (pytest + mypy).
  2. Integration tests (data collector + strategy engine). 
  3. Build/push Docker images.
  4. Deploy to staging (paper trading) then production after approvals.
- Config split (`config/demo.yaml`, `config/live.yaml`).

### Data Storage Recommendations
- **Redis** for latest quotes and inter-service queues.
- **TimescaleDB/Postgres** for historical OHLC/trade logs/expectancy.
- **S3/object storage** for snapshots, backups, and compliance archives.

### Secrets & Access
- Use `.env` for local dev, but production keys go into a secrets manager (AWS Secrets Manager, Vault, etc.).
- Principle of least privilege: execution service only knows trade keys; dashboard is read-only.

### Next Implementation Steps
1. Scaffold FastAPI data collector with redundant feed connectors.
2. Split current Streamlit app into modules (strategy engine vs dashboard).
3. Introduce Redis queue for signals and implement orchestration layer skeleton.
4. Add Prometheus exporters for feed latency + risk metrics.
5. Convert Streamlit dashboard to consume REST endpoints instead of direct data frames.
