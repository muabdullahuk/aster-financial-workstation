# Scope and acceptance checks

Aster is a local research application. The browser sends requests to the Python service. SQLite holds the local ledger and cached observations. Launching the application can contact external market data providers. No trading or broker integration is included.

| Requirement | Evidence in the offline suite | Remaining boundary |
| --- | --- | --- |
| Replaying a transaction must not double a position | Average-cost replay, conflict and rollback tests | The operator must reconcile imported statements |
| Missing or stale prices must remain distinguishable | As-of marks and stale cache cases | No guarantee of continuous source availability |
| Analytical models must agree with reference examples | Par bond, option quadrature and discounted cash flow tests | Estimates depend on supplied assumptions |
| Incomplete candles must not enter historical estimates | Gap and unfinished candle tests | Source data may subsequently be revised |
| Stored data must be recoverable | Backup version and database compatibility tests | Keep personal backups outside source control |

For test commands see [the README](../README.md). The [provider matrix](PROVIDERS.md) describes source-specific limitations. Historical receipts are dated examples. Review current provider health in the application before interpreting a result.
