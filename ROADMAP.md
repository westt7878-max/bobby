# Engineering backlog and milestones
| Milestone | Work | Exit evidence | State |
|---|---|---|---|
| M0 | Charter, architecture, backlog, acceptance matrix, repository | Approved public baseline published and verified | Complete — verified |
| M1 | Core package, event schema, synthetic generator, config, minimal ledger/API/UI | Reproducible demo and unit tests | Approved |
| M2 | Historical/live adapter, data quality, immutable storage, replay | Timestamp/sequence and replay tests | Conditionally approved; genuine feed blocked |
| M3 | Causal features, seven agents, baselines, registry, intelligence UI | Leakage tests and research-only comparisons | Conditionally approved; genuine-data validation open |
| M4 | Decision engine, paper orders, costs, risk limits | Fill/reconciliation/kill switch tests | Conditionally approved; genuine data and persistence open |
| M5 | Cost stress, baseline comparison, untouched test, reports | Reproducible negative or positive results | Conditionally approved; financial validation open |
| M6 | Dashboard, automation, monitoring, recovery, model drift and data health | Integrated demo and operational tests | Conditionally approved; production operation open |
| M7 | Persistent deployment, security, load tests | Technical acceptance gate | Conditionally accepted; Gate A partial |
| M8 | Live-data paper sessions, financial evaluation | Operational gate and separate viability report | Engineering beta published; operational gate blocked |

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

### M6 operational foundation and M7 acceptance
- M6: SQLite WAL journal, atomic command/checkpoint writes, deterministic recovery and digest comparison, persisted halt, bounded synthetic scheduler, monotonic watchdog, local command centre and session report.
- M7: actual process-crash and disk-full drills, OS-level single-instance ownership, durable fail-closed fault interlock, independent watchdog supervisor, authenticated deployment, private filesystem permissions, backups and tested restore, browser functional/accessibility checks, high-resolution load and soak tests. Harden emergency stop against concurrent actions; no public execution endpoint.
- M7: configuration/schema migration and rollback, multiple sessions with cumulative account/risk accounting, immutable reports and data/model provenance checks. Keep scheduler paused after restart and require owner review.
- M8: licensed genuine market data, provider reconnect/session and contract lifecycle, actual costs and FX, validated models, five live-data paper sessions and separate financial gate. No real-money execution; no paid services without owner approval.

### RC1 evidence and remaining gates
Run 44 on 22a6357: 75 Python tests, Chromium smoke and isolated Docker execution passed. M7 engineering release delivered; Gate A remains partial. Five representative operational sessions, persistent host installation, disk-full/power-loss drills, accessibility/security audit, multi-session accounting and actual execution calibration remain open. M8 genuine-data gate remains blocked. No live orders or paid purchases.

### M8 beta1
Five distinct bounded synthetic operational drills (normal, restart, manual halt, watchdog, backup restore); explicit readiness endpoint and UI. Verification pending CI. Genuine data, persistent hosting, multi-session cumulative accounting, actual FX/costs, security/accessibility review and physical storage-failure tests remain open. No automatic model activation or real routing. No paid purchases.

Operational beta completion: bounded offline cumulative synthetic campaign runner added (bobby/campaign.py), with per-session durable journals, account carry-forward, cumulative peak and halt checks. Tests authored; verification tracked in CI. No actual exchange-session scheduling or live data. Databento historical introductory credits and sample datasets, CME DataMine limited samples identified; entitlement and suitable MES/MNQ data acquisition remain outstanding. No paid purchases. Persistent host and static demo deployment remain unresolved.

## V1.1 Alpha Intelligence research increment
A1: private Databento MBP-1 CSV reader and receive-time one-second alignment, repeated exchange sequence values retained. A2: imbalance, microprice, OFI, return, volatility, peer return and spread. A3: descriptive lag correlations and cost-adjusted delayed quote labels. A4: regularized logistic candidates, constant baseline, independent calibration buckets and purged chronological partitions. A5: 4/6/8 tick extra-cost scenarios are illustrative, not actual fees or fills. A6: read-only Alpha Research Centre and private local CLI. No model activation. Genuine paired run blocked by missing separately accessible MES file and licence confirmation. Single historical window cannot establish edge. Previous campaign CI run 52314530565 verified 80 tests and three jobs. V1.1 tests authored; verification tracked separately. No data or credentials published, no purchases or real orders.
