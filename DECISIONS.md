# Decision and risk register (public)
D001 Owner approved paper-only aggressive research with milestone reviews; private financial configuration excluded. No paid purchases without explicit approval.
D002 Owner explicitly authorised use of existing public bobby repository, replacing prior private repository requirement. Modular Python monolith initially, Netlify optional UI, no live order routing.
D003 Proposed research limits: one micro contract total initially, daily loss cap and drawdown halt configurable, max holding 60 seconds; no trade when margin or FX unavailable in realistic mode. Validate separately; stress scenarios may exceed limits only in isolated tests.
D004 Synthetic fixtures never constitute financial evidence; distinguish synthetic/historical/live data. No fabricated fills or performance claims.
D005 Financial screening proposal: positive net expectancy, profit factor >1.25, Sharpe >1.5, drawdown <5%, positive under 1.5x costs, >=10,000 out-of-sample trades where available plus 30 forward sessions. Use session-block uncertainty and independent final data; no forced trades.
Blockers: data provider, FX feed, actual fees/margin and persistent server not selected. No paid commitments.
