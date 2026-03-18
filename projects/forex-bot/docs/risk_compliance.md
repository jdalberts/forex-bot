# Risk & Compliance Plan

## Risk Management Framework

| Control | Description | Status |
|---------|-------------|--------|
| **Per-trade risk** | Default 0.5% equity per trade; configurable per strategy/regime (e.g., 0.25% in calm markets). | To implement |
| **Session cycle** | User picks duration (30/45/60/90 min) and max trades per strategy. Cycle manager enforces cooldown. | Existing in demo, needs hard limits |
| **Daily loss cap** | Stop trading for the day after configurable drawdown (e.g., -3R or -2%). Requires logging + alert. | To implement |
| **Equity guard** | Reduce risk by 50% after soft drawdown, halt after hard drawdown until manual reset. | To implement |
| **Correlation guard** | Track exposure across correlated pairs (EURUSD/GBPUSD, etc.) and block new trades if exposure > threshold. | To implement |
| **News blackout** | Integrate calendar feed; disable strategies X minutes before/after high-impact events. | To implement |
| **Spread/slippage filter** | Monitor live spread; reject trades when spread > median + n*std. | To implement |
| **Kill switches** | Manual override + automatic kill after API errors, stale data, or risk breach. | To implement |

## Compliance & Operational Checklist

1. **Data Licensing & Terms**
   - Ensure broker and Alpha Vantage/Yahoo terms allow automated access and storage.
   - Document data retention policy.

2. **API Key Management**
   - Store keys in Vault/secret manager.
   - Rotate periodically; audit access.

3. **Audit Logging**
   - Immutable log of signals, approvals, orders, fills, and errors.
   - Timestamped and backed up (S3 + Glacier).

4. **Regulatory Scope**
   - Trading own capital: no license generally required (confirm local jurisdiction—FSCA for SA).
   - Offering signals or managing client funds: may trigger CTA/investment manager licensing.
   - Include risk disclosures in docs/UX if shared externally.

5. **Security Requirements**
   - TLS for all service-to-service communication.
   - Dashboard auth (OAuth/SAML or at least password + 2FA).
   - Input sanitization on broker/news feeds.

6. **Business Continuity**
   - Document recovery plan (restart services, failover to backup server).
   - Daily backups of DBs and configs.

7. **Monitoring & Alerting**
   - Alerts for: feed latency, news blackout active, drawdown breaches, kill switch triggered, deployment failures.
   - Pager/Slack escalation path.

## Implementation Sequence
1. Add news/calendar feed integration + blackout toggles.
2. Implement session manager with persistent state + manual reset UI.
3. Build equity/drawdown tracker with dynamic risk scaler.
4. Introduce correlation/exposure guard.
5. Wire spread monitor and kill switch triggers.
6. Add audit logging + backups + documentation.
7. Review legal requirements before flipping to live trading.
