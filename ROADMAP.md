# Engineering backlog and milestones
| Milestone | Work | Exit evidence | State |
|---|---|---|---|
| M0 | Charter, architecture, backlog, acceptance matrix, repository | Approved public baseline published and verified | Complete — verified |
| M1 | Core package, event schema, synthetic generator, config, minimal ledger/API/UI | Reproducible demo and unit tests | Approved |
| M2 | Historical/live adapter, data quality, immutable storage, replay | Timestamp/sequence and replay tests | Conditionally approved; genuine feed blocked |
| M3 | Causal features, seven agents, baselines, registry, intelligence UI | Leakage tests and research-only comparisons | Conditionally approved; genuine-data validation open |
| M4 | Decision engine, paper orders, costs, risk limits | Fill/reconciliation/kill switch tests | Conditionally approved; genuine data and persistence open |
| M5 | Cost stress, baseline comparison, untouched test, reports | Reproducible negative or positive results | Synthetic research foundation published; review pending |
| M6 | Dashboard, automation, monitoring, recovery, model drift and data health | Integrated demo and operational tests | Not started |
| M7 | Persistent deployment, security, load tests | Technical acceptance gate | Not started |
| M8 | Live-data paper sessions, financial evaluation | Operational gate and separate viability report | Not started |

Dependencies: licensed exchange data selection (M2); persistent hosting (M6/7); owner approval of paid services. Do not block synthetic development on these. Keep each change reviewable; commit tests and evidence with code.

## Expanded UI and intelligence roadmap
- M3: local intelligence monitor, horizon selector, model registry metrics, challenger comparisons and roadmap panel; no promotion.
- M3 follow-up: integrate licensed quote data; train both contracts, multiple chronological folds and untouched final test; calibration, uncertainty, drift and data-gap diagnostics.
- M4: nanosecond execution clock, explicit order state, latency and partial fills; independent risk gate, cost-aware abstention and immutable decision journal.
- M5: research lab with split boundaries, session-block uncertainty, baseline and cost sensitivity, out-of-sample report; no profitability claims from synthetic data.
- M6: unified authenticated command centre with market data health, model health, equity and ledger, risk and kill switch, agent activity, project roadmap and end-of-session reports. No live execution controls.
- M7/M8: persistent deployment and recovery, browser accessibility and functional tests, genuine live-data paper sessions, separate financial acceptance gate.

### M4 follow-up and M5 research laboratory
- Replace fixture predictions with provenance-checked, independently validated model outputs; no automatic activation.
- Integrate licensed quote batches, timestamped FX, actual fee/margin schedules, market sessions, contract rolls and stream watchdogs.
- Expand journal to durable transactional storage, restart recovery, position reconciliation and explicit order identifiers across sessions.
- Validate fill assumptions with genuine depth/trade data; latency distributions, liquidity depletion, order acknowledgements and conservative queue models.
- M5 UI: equity curves, gross/net costs, drawdown, no-trade and simple baselines, cost stress, purged walk-forward validation, untouched holdout and session-block confidence intervals.
- M6: authenticated operational control centre, real-time status, persistent kill latch and supervised restart; never add real-money routing in beta.

### M5 follow-up and M6 operational command centre
- M5: fixed research hypotheses, expanding chronological session folds, purged label intervals, two reserved synthetic holdout sessions, M4 execution replay, eight standalone strategies and three cost scenarios, session bootstrap, report API and research dashboard.
- Genuine-data gate: acquire licensed quotes; freeze independent final holdout before tuning, independently validate both instruments, calibrate cost and latency assumptions, evaluate multiple-testing bias, sample dependence and capacity. No financial claims from fixtures.
- M6: durable local SQLite transaction journal and configuration, atomic checkpoint/replay recovery, persisted halt latch, session scheduler and watchdog, unified navigation, data/model/risk health views, end-of-session reports and private configuration. No real-money order routes. Hosting and paid services require separate approval.
- M7: authenticated deployment, backup and restore drills, browser end-to-end and accessibility tests, load tests, security review. M8: genuine live-data paper sessions and separate financial gate.
