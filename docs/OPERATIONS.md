# Operator and developer manual

## Deployment

Run one server per state directory. Use Python 3.11 or newer, a modern browser, outbound HTTPS and WSS. Install requirements.txt for the server-side WebSocket relay; the REST workstation also runs with the standard library alone. The tested native runtime is Python 3.12.14 on Linux. ChromeOS users can run it inside their Linux development environment. On Windows run `py -3 app.py` from the extracted Aster folder. On macOS or Linux use `python3 app.py`. Open http://127.0.0.1:8765 in the browser. Keep the process running to collect observations and evaluate alerts. Stop with Ctrl+C. First startup populates an empty cache. A feed may take several polling cycles to recover from a provider timeout.

Optional container deployment: copy .env.example to .env, then run `docker compose up --build -d`. Stop using `docker compose stop`. Named volume aster-state contains the database. Container launch configuration supplied; Docker execution was unavailable on the build host. Native deployment was exercised. The container binds its published port to loopback. Local model access works with native Ollama and native Aster on the same host; the Compose service is intentionally independent of host model servers.

## Desktop controls

Press / for instrument search or HELP. Select a suggestion and press Enter. Commands persist in this browser's history. AAPL EQUITY and HSBA EQUITY open issuer disclosures. GBPUSD FX opens dated reference conversion. GOLD CMDTY opens the monthly benchmark. BTC MARKET opens the trade stream and the separately polled aggregate trades. Each cell identifies the quote unit. A trade and the previous completed daily candle are distinct observations. The clock is Europe/London; exchange trade times and internal retrieval times use UTC. World Bank annual periods retain year precision.

Drag panel headings to rearrange panels in a two-column workspace. Resize the bottom edge of a chart. Workspace, range, chart style, watchlist, explorer search and sort persist per browser origin. Expand enters a fullscreen panel; Esc exits. Use another browser window for a second monitor. SVG-free canvas renders local chart data. Hover for sample dates, use the range controls, select candlesticks on crypto, or export CSV/PNG. The chart range changes the plotted sample; full-sample analytical readings are labelled separately. Macro, commodities and interest-rate series have different units. Comparing their raw levels is rarely meaningful.

The policy wire links publisher headlines to the original release. Searchers can filter by title. Filing links open the SEC accession index for the issuer. NEWS is a central-bank release feed. Security-specific articles, calendars, broker recommendations and estimates are backlog items.

PORT records buy/sell transactions in separate single-currency books. Enter execution price and fees already expressed in book currency. Fractional units are supported, with a maximum twelve decimal places. Same-date trades retain entry order. Average cost includes buy fees. Realised proceeds deduct sell fees. The ledger uses economic weighted-average cost, unsuitable for UK tax or statutory share matching. Exports contain the import headers id, book, currency, symbol, day, side, quantity, price, fee. Each row requires a unique UUID; reuse the exact row to import idempotently. File import is atomic, up to 500 transactions. All trades in a book must use its currency. Short positions are unsupported. RISK records dated manual marks in book currency and calculates as-of holdings values, unrealised P&L and weights. A missing same-day mark suppresses portfolio totals. Cash balances, dividends, live FX-converted mark-to-market and time-weighted portfolio performance are outstanding.

ALERTS evaluate a threshold on new daily candles or reference observations strictly after the creation UTC date. Conditions are inclusive. Triggered rules retain the observation date, value and evaluation time. A restart checks the available source history for a missed breach. Long outages beyond the available history can leave gaps. In-app only; keep the backend running. Removing a rule also removes its history. Model assumptions and backtests are user initiated. Model results are theoretical.

Optional AI mode: run Ollama locally with an installed local model, set ASTER_LOCAL_MODEL to its local name before launching the native server, and use AI. The app returns only server-owned records selected by ID; the model cannot write prices, citations, trades or portfolios. No model was installed or downloaded during verification. The optional SEC contact is a server-side identifier for SEC requests only. Read .env.example for native environment names; native Python does not automatically load .env.

## Persistence and security

Single-user device boundary: local operating-system access controls protect the application. No production remote authentication. Bind loopback only. Do not expose the port via tunnels or public reverse proxies. Cover remote authentication, TLS, user isolation and deployment review before remote access. In a shared operating-system account another local process can access the ledger. File permissions limit other OS users on POSIX. Encryption at rest depends on the device. Use full-disk encryption for sensitive records.

GET request Host allowlist, cross-site checks, explicit per-process mutation token, origin checks, same-origin browser policy, bounded payloads, SQL bindings and CSP protect the desktop boundary. All provider destinations are fixed. One process accepts at most 360 allowed requests per rolling minute. No API keys or trading endpoints are in the client. The only direct external browser data connection is the public Binance WebSocket. The Python relay offers the same public trades to browsers whose direct stream is unreachable. SEC and RSS links open external publishers only on click. Container runs as an unprivileged user. Python standard library and OS/browser patches are maintained through the user's runtime; CI checks code behavior. No external penetration test or full dependency audit was performed.

Create a consistent database backup with `python3 backup.py /private/path/aster-2026-11-25.db`. The command refuses an existing destination and runs SQLite integrity_check. For a non-destructive restore, stop the server, create a new private directory, copy the backup there as aster.db, and launch with ASTER_STATE set to the new directory. Keep the original state directory until verified. Browser preferences are stored separately and do not transfer with the database.

## API contracts

All JSON responses are same-origin; errors include an error string. Desktop GET /api/desk supplies a session token, catalogue summaries, worker heartbeat and alert list. Send X-Aster-Token on POST. 400 indicates invalid inputs, 403 rejected local session, 404 unknown path, 429 local rate budget. Unknown financial fields remain null or absent. Never treat them as zero.

| Route | Contract |
|---|---|
| GET /api/series/{id} | Catalogue metadata, rows, last and previous observation, retrieval time, source URL, status, errors and applicable analytics. Rows retain source date precision. |
| GET /api/stream/{spot-id} | Recent validated WebSocket events, exchange event times, local receipt times, connection state and attempt count. |
| GET /api/tape/{spot-id} | Recent venue-stamped aggregate trades, quantities, quote currency, provider status and retrieval time. |
| GET /api/ledger | Transaction rows and average-cost position accounting. |
| POST /api/ledger | id, book, currency, symbol, day, side, quantity, price, fee. Idempotent UUID. |
| POST /api/ledger/import | csv string with journal headers. Whole-file transaction. |
| POST /api/ledger/mark, /api/ledger/valuation | book, day; mark additionally takes symbol and price. |
| POST /api/alerts, /api/alerts/remove | instrument, direction (above/below), threshold; removal takes id. |
| POST /api/model/options | s, k, t (years), r, sigma. Rates in decimals. |
| POST /api/model/dcf | fcf, growth, wacc, terminal, years, net_debt, shares. |
| POST /api/model/bond | face, coupon, ytm, years, frequency. Coupon/yield in decimals. |
| POST /api/correlation | left and right IDs of distinct series within one supported group. |
| POST /api/backtest | instrument, window and bps. Requires daily spot candles. |
| POST /api/research | query string. Optional local model selects existing public evidence IDs. |

## Troubleshooting

- **Unavailable or stale feed.** Open HEALTH. Check the last error, last successful retrieval and observation period. A successful request can return an old observation. A 403/451 can reflect geographic or provider policy. Do not bypass restrictions. A 429 indicates a quota response; allow the worker to back off.
- **Disconnected trade stream.** The browser must reach the exchange WSS endpoint. Historical candles and independently polled REST trades remain distinct. An old trade snapshot is marked stale. A missing stream produces no live price.
- **Prices differ.** Inspect the exchange, quotation currency, timestamp and observation type. USDT is distinct from USD. ECB rates are reference fixings. Treasury observations are yields. Monthly commodity averages differ from spot trades and contract settlements.
- **Blank startup.** Use the exact loopback URL printed at launch. Opening index.html from disk bypasses the required API. Check that your Python version is supported. A busy port can be changed with ASTER_PORT.
- **No new commodity observations.** Inspect the World Bank's current workbook listing. The URL is publication-family-specific; verify sheet headers and units before changing pinksheet.URL.
- **Cache and portfolio relocation.** Set ASTER_STATE before launch and ensure the user can write the directory. Never operate two schedulers against the same state.
