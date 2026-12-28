# V1.0 engineering beta — Linux local installation
Requires Python 3.13 and Linux (fcntl locking). Clone the develop branch, run python -m unittest discover -s tests -v. No package dependencies for engine. Set a unique strong local password via read -rs BOBBY_PASSWORD; export BOBBY_PASSWORD (at least 24 characters). Set private simulated capital/loss/drawdown values at runtime, not in Git. Start:
```sh
python -m bobby --capital "$BOBBY_CAPITAL" --daily-loss "$BOBBY_LOSS" --drawdown "$BOBBY_DRAWDOWN" --serve --db data/private/operations.sqlite
```
Browse http://127.0.0.1:8000, username bobby. Basic auth is loopback only; never expose the HTTP port publicly. For remote access use an SSH tunnel to the host, not public port forwarding. The CLI sets restrictive umask. Use a private directory owned by the process user. Persistent server refuses missing/short password. In-memory test helper is not deployment mode.
Docker Compose recipe is Linux host-network only, non-root, read-only root filesystem and named state volume. Set private environment variables above and run docker compose up --build. Docker image build and network-isolated CLI replay passed CI run 44; persistent Compose deployment is unverified. No auto-restart. Do not use a paid host without owner approval.
External supervisor example:
```sh
mkdir -p data/private
python -m bobby.release supervise data/private/heartbeat unused python -m bobby --capital "$BOBBY_CAPITAL" --daily-loss "$BOBBY_LOSS" --drawdown "$BOBBY_DRAWDOWN" --serve --db data/private/operations.sqlite --heartbeat data/private/heartbeat
```
Supervisor kills a child with stale heartbeat, never restarts it. After abrupt shutdown, next persistent server startup latches halt and reconciles committed commands. No automatic unhalt. Keep the database, dirty marker and lock together; never delete a dirty marker to bypass review.
Offline backup and restore: stop server, then python -m bobby.release backup /absolute/state.sqlite /absolute/new-backup.sqlite ; python -m bobby.release restore /absolute/new-backup.sqlite /absolute/new-restored.sqlite. Targets must not exist. Restore into a separate private path and verify replay, account and halt state before use. Backups are sensitive; do not publish. Do not restore an older backup as an active session without operator reconciliation; crash marker is external to the DB and not copied. No automatic migration or rollback.
Static demo: publish only public-demo directory from develop on confirmed Free Netlify team; no functions, API proxy, secrets or private data. Free Netlify project created; static deployment blocked by npm registry connectivity in the execution environment. See netlify.toml and current plan limits. 

Netlify demo project: https://app.netlify.com/projects/bobby-ai-microtrader-demo. Free team confirmed. Project created, no published deploy verified. Deployment command requires npm registry access, unavailable in current execution environment. Publish only public-demo assets; no operational engine or private data. No paid workaround authorized.

Run python -m bobby.beta_drills for isolated synthetic operational evidence. Each drill uses a generic fixture account and independent temporary database, not continuous live operation. Existing database command digests preserved; no automatic schema migration. Operational readiness remains blocked.
