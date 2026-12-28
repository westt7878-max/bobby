# Engineering backlog and milestones
| Milestone | Work | Exit evidence | State |
|---|---|---|---|
| M0 | Charter, architecture, backlog, acceptance matrix, repository | Approved public baseline published and verified | Complete — verified |
| M1 | Core package, event schema, synthetic generator, config, minimal ledger/API/UI | Reproducible demo and unit tests | Approved |
| M2 | Historical/live adapter, data quality, immutable storage, replay | Timestamp/sequence and replay tests | Foundation delivered; genuine feed blocked |
| M3 | Causal features, baselines, agent interfaces, model registry | Leakage tests and walk-forward reports | Not started |
| M4 | Decision engine, paper orders, costs, risk limits | Fill/reconciliation/kill switch tests | Not started |
| M5 | Cost stress, baseline comparison, untouched test, reports | Reproducible negative or positive results | Not started |
| M6 | Dashboard, automation, monitoring, recovery | Integrated demo and operational tests | Not started |
| M7 | Persistent deployment, security, load tests | Technical acceptance gate | Not started |
| M8 | Live-data paper sessions, financial evaluation | Operational gate and separate viability report | Not started |

Dependencies: licensed exchange data selection (M2); persistent hosting (M6/7); owner approval of paid services. Do not block synthetic development on these. Keep each change reviewable; commit tests and evidence with code.
