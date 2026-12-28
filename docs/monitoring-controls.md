# Monitoring and governance controls

Baseline figures are weeks 1-5 of [`data/weekly_metrics.csv`](../data/weekly_metrics.csv). Each threshold sits just outside normal week-to-week variation, so it stays quiet in healthy weeks and fires early when things change.

| Control | What it checks | Threshold that triggers action | Action |
|---|---|---|---|
| Drift alert | Weekly PSI on model inputs | Warn at PSI >= 0.10 for 2 consecutive weeks; page at PSI >= 0.20 | Owner investigates within 2 business days |
| Wrongful-decline alert | Weekly false-positive rate on legitimate transactions | > 2.8%, or > 12% above the trailing baseline | Page the model owner; review the decline threshold |
| Quality-decay alert | Precision and recall on labeled outcomes | Precision down 3 pp or recall down 2 pp from baseline | Investigation and retrain ticket |
| Alert-rate guardrail | Share of transactions flagged | > 4.3% (baseline 4.05%) | Early-warning ticket |
| Model on-call | A named owner acknowledges the alerts above | Not acknowledged within 24 h | Escalate to the business approver |
| Promotion gate | Challenger vs. champion before any rollout | Any gate criterion in the model card unmet | Block promotion |
| Shadow, then canary | Live behavior before full traffic | Shadow >= 1 week; 10% canary >= 1 week passing the gate | Roll forward or back |
| Rollback runbook | Who reverts, on what signal, how fast | A gate metric failing for 2 consecutive days | Revert to the previous version within 1 hour |
| Drift check in CI | New training or serving data vs. reference | PSI >= 0.20 on any key feature | Block the release |
| Fairness regression test | Wrongful-decline rate by region | Any region > 1.25x the best region | Block the release or require mitigation |
| Documentation as a release blocker | Model card updated; decision logged | Either one missing | Block the release |

**Back-test on this data:** the wrongful-decline alert, precision-decay alert and alert-rate guardrail all fire in week 6. The drift warning follows in week 7 (its second consecutive week at PSI >= 0.10), and the PSI page fires in week 9.
