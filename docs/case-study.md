# Case study: governing a fraud model after it ships

**Role:** model-governance reviewer. **Question from leadership:** is the production fraud model still healthy, should the retrained challenger replace it, and how do we stop silent degradation from happening again?

All figures come from the synthetic data in [`data/`](../data) and are reproduced by `python -m analysis.report` (output in [`reports/results.md`](../reports/results.md)).

**Recommendation:** promote the challenger behind a **10% canary**, and move to 100% only after its p95 latency stays under the 250 ms SLA for 7 straight days and no region's wrongful-decline rate is more than 1.25x the best region's.

---

## 1. Monitoring diagnosis

The model is **not healthy**. Weeks 1-5 are flat and serve as the baseline. From week 6 on, every quality metric moves the wrong way, while latency, the only metric anyone was paged on, stays well inside its SLA.

| Metric | Weeks 1-5 | Week 6 | Week 9 | Week 12 |
|---|---|---|---|---|
| Recall | 81.0% | 79.8% | 76.1% | 73.8% |
| Precision | 40.0% | **36.6%** | 28.9% | 24.6% |
| Wrongful-decline rate | 2.48% | **2.82%** | 3.82% | 4.62% |
| Alert rate | 4.05% | **4.36%** | 5.27% | 6.00% |
| PSI (input drift) | 0.054 | **0.11** | **0.22** | 0.30 |
| p95 latency | 173 ms | 174 ms | 178 ms | 183 ms |

- **Earliest signal that warranted a review: week 6.** All five watched metrics left their baseline range in the same week.
- **Documented investigation threshold (PSI >= 0.20) crossed: week 9.**
- **Why three weeks apart:** PSI summarizes *input* drift and lags the customer harm, which shows up first in precision and wrongful declines. And PSI was logged but never alerted, so it sat above 0.20 for four weeks with nobody looking. Paging covered infrastructure only, so customer complaints became the alarm.
- **Impact:** about **4,500 extra legitimate customers declined** in weeks 6-12, compared with the baseline rate. Caught fraud stayed roughly flat, so the extra declines were nearly all good customers.

## 2. Testing and promotion decision

Shadow A/B: both models scored the same 25,000 transactions (500 fraud). The champion's numbers match production week 12, so the test reflects the drifted model as it runs today.

| | Champion | Challenger |
|---|---|---|
| Recall | 370/500 = 74.0% | 428/500 = **85.6%** |
| Precision | 24.6% | **38.6%** |
| Wrongful-decline rate | 4.63% | **2.78%** |
| Net cost (missed fraud $450, wrongful decline $30) | $92,520 | **$52,800** |
| p95 latency (SLA 250 ms) | 183 ms | **262 ms (over by 12 ms)** |

- **Significance:** recall difference +11.6 pp, two-proportion z = 4.57, p ~ 5e-6, 95% CI [+6.7, +16.5] pp. Because both models scored the same cases, the paired McNemar test is the more appropriate (and more powerful) check: 70 fraud cases only the challenger caught vs. 12 only the champion caught, chi2 = 39.6, p ~ 3e-10. A paired bootstrap gives a tighter 95% CI of [+8.2, +15.2] pp.
- **Was the test big enough?** With 500 fraud cases it had 99.6% power for the observed gap, but it could only reliably detect gains of 7.4 pp or more. Confirming a 3 pp gain would take ~3,200 fraud cases per arm, about 3 weeks of shadow traffic, so the promotion policy sets shadow duration from a power calculation.
- **Cost:** the challenger saves $39,720 per 25,000 transactions (43%), or about **$80,000 and ~900 fewer wrongful declines per week** at production volume.
- **Latency:** the one blocker. A 12 ms overrun is fixable with more CPU per pod, caching or model compression, but the SLA is a hard requirement, so it gates full rollout.

**Decision: conditional promotion.** Keeping the champion is the most expensive option. A rollback doesn't help, because an older version faces the same drifted inputs. A plain hold costs ~$80,000 a week. A canary captures most of the benefit while the latency fix lands.

## 3. Governance artifacts

- **Model card:** [`docs/model-card.md`](model-card.md). It names an owner, limitations, known drift, fairness findings, the monitoring plan, the promotion gate and the rollback plan.
- **Adverse-action reasons:** the API returns the top three drivers of every non-approval as plain-language sentences ([`service/model.py`](../service/model.py)). Examples:

| Top drivers | Customer-facing reason |
|---|---|
| txns_last_hour, amount_vs_usual, distance_from_home | Several purchases were attempted on your card within the last hour; the amount was higher than you usually spend; and it was made far from your usual location. |
| amount_vs_usual, new_device, distance_from_home | The amount was higher than you usually spend; it came from a device we have not seen you use before; and it was made far from your usual location. |
| merchant_risk, distance_from_home, txns_last_hour | The merchant has a higher-than-normal history of fraud; the purchase was made far from your usual location; and there were other recent purchases on your card. |
| new_device, late_night, amount_vs_usual | It came from a new device, at an unusual late-night hour for you, and for more than you usually spend. |
| distance_from_home, txns_last_hour, late_night | It was made far from your usual location, several purchases were attempted within the hour, and it was late at night for you. |

Every notice ends with a way to confirm the purchase. Reasons never mention region or score values.

- **Audit-trail entry:**

| Field | Entry |
|---|---|
| Decision | Conditional promotion: 10% canary; 100% gated on p95 < 250 ms for 7 days and region ratio <= 1.25x |
| Models | Champion registry version -> challenger registry version |
| Evidence | Weekly metrics 1-12; A/B: recall +11.6 pp (p ~ 5e-6), cost -43%, p95 262 ms; West ratio 1.86x |
| Reproducibility | Evaluation-set hash, pipeline commit, feature-definition version |
| Approvers | Model owner, fraud-operations lead, model-risk/compliance |
| Next review | End of canary, then monthly |

## 4. Critique and missing controls

Existing controls were all **pre-release** (unit tests, a holdout evaluation) or **infrastructure** (latency and error paging). Nothing watched model quality after launch. The full control set, each with a check, a threshold and an action, is in [`docs/monitoring-controls.md`](monitoring-controls.md). With those thresholds, the wrongful-decline and precision alerts would have fired in **week 6**, three weeks before the documented PSI threshold and well before complaints.

## 5. Fairness slice and mitigation

| Region | Challenger wrongful-decline rate | Ratio to best |
|---|---|---|
| North / South / East | 2.29% | 1.00x |
| **West** | **4.24%** | **1.86x** |

Region is not a model input, so a proxy is the likely cause. The `late_night` feature was computed in a single server time zone, so ordinary evening purchases in western time zones looked like 2 a.m. activity. A four-fifths check on *approval* rates (95.8% / 97.7% = 0.98) would pass and hide this, which is why the gate uses the false-positive (wrongful-decline) rate instead.

**Mitigation (implemented in the service):** compute `late_night` in the cardholder's local time (`utc_offset_minutes`, see `is_late_night()` and its test), and send borderline scores to step-up authentication instead of a hard decline. **Expected effect:** bring West to <= 1.25x the other regions (~120 fewer wrongful declines per 6,125 West transactions), with West recall falling no more than 1 pp, verified in the canary.
