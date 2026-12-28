# Engineering backlog and milestones
| Milestone | Work | Exit evidence | State |
|---|---|---|---|
| M0 | Charter, architecture, backlog, acceptance matrix, repository | Approved public baseline published and verified | Complete — verified |
| M1 | Core package, event schema, synthetic generator, config, minimal ledger/API/UI | Reproducible demo and unit tests | Approved |
| M2 | Historical/live adapter, data quality, immutable storage, replay | Timestamp/sequence and replay tests | Conditionally approved; genuine feed blocked |
| M3 | Causal features, seven agents, baselines, registry, intelligence UI | Leakage tests and research-only comparisons | Implementation published; test verification pending |
| M4 | Decision engine, paper orders, costs, risk limits | Fill/reconciliation/kill switch tests | Not started |
| M5 | Cost stress, baseline comparison, untouched test, reports | Reproducible negative or positive results | Not started |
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
