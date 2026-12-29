# Release status and continuation register

## Acceptance boundary

This is the first operational release of the workstation. Rows below classify the entire requested module, including the outstanding scope, even when individual functions passed tests. REQUIREMENTS.md maps the core functions to offline acceptance checks. All further data rights and subscription costs require a separate decision before activation.

| Requested module | Status | Delivered or verified evidence | Outstanding acceptance work |
|---|---|---|---|
| Global market overview | Partially operational | Linked cross-asset desk, stored watchlist, dated observations, health and official wire | Licensed indices including FTSE 100/250, country/sector breadth, session calendars |
| Equity research | Partially operational | Apple and HSBC filing histories; sourced Apple revenue, assets, income and matched net margin | UK/US quotes, more issuers and accounts, corporate actions, valuation and ownership history |
| Cryptocurrency | Partially operational | Binance spot candles and trade views, export, signal readings and historical risk | Order book, depth, exchange comparisons, futures, funding and on-chain metrics |
| FX | Partially operational | Seven ECB direct/derived daily pairs, converter, historical chart, correlations | Intraday/exotic quotes, policy differentials and relative strength heatmap |
| Commodities | Partially operational | Eight monthly World Bank benchmarks with units and history | Futures chain, inventory and supply/demand feeds |
| Fixed income | Partially operational | Daily US par curves and historical comparison, spread inspection, coupon bond price and sensitivities | Gilt curve, credit data, YTM inversion, settlement conventions |
| Derivatives | Partially operational | European call/put model and delta | Licensed chains, vol surfaces, remaining Greeks and payoff scenarios |
| Global macro | Partially operational | Real GDP growth and CPI inflation across UK, US, euro area, China, Japan | Release calendar, policy rates, vintages, revisions metadata and wider indicators |
| News and events | Partially operational | Searchable dated Federal Reserve releases, original source links; EDGAR links | Broader licensed wire, geo/earnings calendars and watchlist news |
| Technical charting | Partially operational | Linked line/candle charts, hover, ranges, resize, fullscreen, CSV/PNG, EMA/SMA, RSI, MACD, Bollinger, spot ATR | Intraday chart periods, overlays, volume profiles, drawings, remaining indicators |
| Fundamental modelling | Partially operational | DCF with transparent inputs; selected reported Apple facts and net margin | WACC decomposition, DDM, peers and modelling scenarios |
| Quant laboratory | Partially operational | Costed SMA backtest, common-interval correlations, volatility, drawdown | Broader strategies, point-in-time universe, optimisation, factor/risk models, ML |
| Portfolio and risk | Partially operational | Multi-book average-cost ledger, atomic journal import/export, realised P&L, dated marks, holdings values, weights and unrealised P&L | Cash/dividends, FX translation, benchmark/TWR/MWR, contribution and attribution |
| Market screener | Partially operational | Searchable, sortable source directory with persistent filter and CSV | Multi-factor screening, arbitrary saved rule sets and comparable entity fundamentals |
| AI intelligence | Blocked by external dependency | Local Ollama integration, server-owned citations and bad-output/absent-model tests | User-installed local model and real-model evaluation; filing summaries and long-form research |
| Alerts | Partially operational | Persistent one-shot daily threshold rules and trigger history, catch-up from available history | Intraday signals, more conditions, delivery integrations |
| Remote deployment | Not started | Native local deployment tested. Container files supplied | Separate remote security design, Docker execution and optional host authorisation |

## Phase record

1. **Feasibility.** Researched source and entitlement boundaries and tested public endpoints. Free-first private local use selected. Global licensed quotes and derivatives history need clarified entitlements.
2. **Design.** Selected local Python/SQLite and browser client; API, security and persistence contracts documented. No public host or account integration.
3. **Ingestion.** REST, RSS, SDMX CSV, SEC JSON, Treasury XML and workbook records exercised. See LIVE-AUDIT.md for actual latest dates and sample sizes; connection tests are point-in-time measurements.
4. **Workstation.** Desktop navigation, persisted watchlists, command execution, charts and linked detail views exercised in Chromium. Full device/browser compatibility matrix remains pending.
5. **Financial modules.** Working vertical slices are listed in the register. No badge of completeness is assigned to the overall institutional scope.
6. **Analytics.** Isolated calculation and accounting tests plus browser workflows. Full-scale model validation and investment strategy evaluation remain outstanding.
7. **QA.** See TESTING.md and raw result files. Long-horizon soak and external security testing pending.
8. **Deployment.** Native local process started and tested; independently runnable source packaging. No paid subscriptions or hosted services activated.
9. **Audit.** Source, manual, troubleshooting, cost comparison, open risks, tests and version history supplied.

## Next engineering increments

1. Add LSE, US equity and index coverage from an explicitly entitled provider. Verify ISIN/MIC and GBX versus GBP, source delay, venue status, corporate actions and delisted instruments. Test actual API account before upgrading status.
2. Add a UK gilt curve adapter using verified official tenors, units and historic observations. Build separate government-curve spread alignment tests.
3. Extend immutable observation and revision history, historical rollovers and publication schedules. Current storage retains the most recently received full provider window. A source's date window limits alert catch-up and backtests.
4. Extend the accounting model to cash, deposits, withdrawals, dividends and historical FX. Introduce TWR/MWR only after independently verified reconciliation.
5. Add price-trigger tests against streamed trades, stream outage/reconnect soak tests and a broader end-to-end chart suite. Verify the optional AI and Docker paths in independently provisioned environments.

## Principal limitations

Successful retrieval can return older source periods, especially annual WDI and monthly commodity data. A current-vintage financial statement or macro series can revise past values. Provider windows differ across instruments. The price-only backtest is an execution approximation on a selected surviving spot asset with user-specified costs; no historical order-book fills. The SEC asset extractor is Apple-specific. The fiscal-year filter must be replaced before generalising to other issuers. Desk data are for private use, and source-specific licensing applies to exports. Long-running uptime requires the user's machine and server to remain available.
