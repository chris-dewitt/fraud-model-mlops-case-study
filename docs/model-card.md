# Model card: card-not-present fraud scorer

| Field | Entry |
|---|---|
| Purpose | Score card-not-present transactions; decline, step up (one-time passcode) or approve. |
| Owner | Fraud ML lead: accountable for model quality, alert response, promotion sign-off and rollback. Business approver: head of fraud operations. |
| Last reviewed | At the promotion decision in [`case-study.md`](case-study.md). Reviewed at each promotion and at least monthly. |
| Inputs | Amount relative to the customer's usual spend, transactions in the past hour, distance from home, merchant risk band, new-device flag, late-night flag (cardholder's local time). Region is **not** an input; it is kept for audits only. |
| Limitations | Fraud is ~2% of traffic, so even a good model's declines are mostly legitimate customers (challenger precision 38.6%). Sensitive to shifts in spending patterns. Reason codes show which features contributed, not what caused the fraud. The evaluation set has only 500 fraud cases. |
| Known drift | Champion PSI rose from 0.05 to 0.30, crossing 0.20 in week 9; quality decay began in week 6. The challenger uses the same upstream features and will drift again without monitoring. |
| Fairness | Challenger wrongful-decline rate is 1.86x higher in West than elsewhere, traced to a time-zone proxy. Mitigated by computing late-night in local time; monitored per region with a 1.25x limit. |
| Monitoring | See [`monitoring-controls.md`](monitoring-controls.md): PSI, wrongful-decline, precision/recall, alert-rate, latency and per-region checks, each with an on-call owner. |
| Promotion gate | Shadow long enough to reach 80% power for the smallest gain worth shipping (`analysis.power.n_per_arm`), and at least 1 week; then 10% canary >= 1 week; then 100%. Must meet all: recall not worse than champion (p < 0.05 to claim better), net cost <= champion, p95 < 250 ms, region ratio <= 1.25x, model card updated, audit entry signed. |
| Rollback | Trigger: wrongful declines > 4.0%, p95 > 250 ms, or recall down > 2 pp, sustained for 2 days. Who: model owner or on-call. How: `kubectl rollout undo` or flip the blue-green selector back. Target time: under 1 hour; logged in the audit trail. |
