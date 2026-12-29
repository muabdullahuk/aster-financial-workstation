# Architecture and calculation reference

Aster is a loopback-only, read-only market client with a private transaction ledger. Native Python, SQLite WAL, browser canvas and a single small optional WebSocket dependency minimise installation and administration for one user. No frontend compilation, CDN, API proxy key, Redis cluster or hosted database is required. PostgreSQL and timeseries partitioning would add operational overhead without addressing a demonstrated bottleneck at this scale.

```mermaid
flowchart TD
 P["Official REST, RSS and workbook sources"] --> I["Bounded fetch and schema validation"]
 I --> S["Atomic SQLite snapshots and feed health"]
 S --> A["Daily alert evaluation"]
 S --> R["Research and calculation API"]
 W["Binance spot WebSocket"] --> T["Validated recent trade buffers"]
 T --> R
 L["Private ledger and dated marks"] --> R
 R --> U["Loopback browser workstation"]
 U --> L
```

## Implementation map

- providers.py owns catalogue identity, trusted URLs and normalisation. pinksheet.py resolves a named spreadsheet via workbook relationships and validates its units. A workbook download and an ECB multi-currency pull are each shared among their component series.
- engine.py starts periodic ingestion with four worker slots, per-feed cache lifetimes, request backoff, source cooldowns and heartbeat. Each successful batch updates payload, retrieval state and applicable alert triggers in one database transaction. Failed retrieval leaves earlier observations unchanged and marks the cached feed stale. Initial failures display unavailability. A verified retrieval measures connectivity only; age of the observation is independent.
- stream.py multiplexes three trade channels over one exchange connection and keeps 12 trades per symbol in memory. It checks trade type, symbol, finite positive values, monotone ID and timestamp. It reconnects after disconnection and idle timeout. microstructure.py provides a separate single-flight REST snapshot with rate-limit handling. The browser can use the public socket directly or display newer relay events sampled from the local API every two seconds. A trade older than 30 seconds loses live status.
- app.py provides local HTTP transport, validation, static content and authenticated local mutation requests. ledger.py contains Decimal-based accounting and transactional import. analytics.py contains pure calculations independent of transports and credentials. research.py lets an optional local LLM select allowlisted evidence; the application owns all displayed numbers and links.
- web contains all browser assets. The active instrument connects registry, history, source details, model selection and export. Tables escape provider and user text. Charting operates on the returned observation array without synthetic interpolation of missing dates. Horizontal observations are equally spaced; the chart is in observation time, not continuous calendar time.
- tests contain isolated synthetic edge cases and independent live audits. No synthetic series, prepopulated holdings or captured exchange prices ship in production.

## Storage and time

feed holds authoritative recent snapshots by instrument, attempt records request status and counts, cooldown records backend scheduling holds. alert stores one-shot rules, observed thresholds and evaluation times. entries contains idempotent ordered trades. marks stores user-supplied book-currency marks with their valuation date. Two versioned SQL migrations create the feed, ledger, marks, cooldown and alert tables. Startup rejects a schema newer than the application. Database files, .env and credentials are excluded from the source distribution. Browser workspace preferences are separate.

Crypto candles carry the UTC session date and only enter history after the stated close. FX data use a calendar date, WDI a reporting year, commodities a reporting month. Filing period, filed date and accession are distinct fields. US GAAP revenue and income accept 350–375-day annual 10-K periods. Apple's annual asset observations are fiscal-year-end instants in September/October. Annual facts use the latest filing for each period and may include restatements. Net margin requires identical start/end and accession. This is current-vintage analysis, unsuitable for historical point-in-time strategy signals. Release timestamps use publisher time converted to UTC. Internal retrieval times use Unix UTC seconds. Provider series comparisons retain original currency or unit. The app does not equate USDT and USD.

## Calculation conventions

| Calculation | Convention |
|---|---|
| GBP cross | ECB quote currency per EUR divided by base currency per EUR on exactly the same observation date. |
| Drawdown and volatility | Close divided by running maximum minus one. Sample standard deviation of simple observation returns multiplied by square root of 365 for spot crypto or 252 for FX. Gaps affect interpretation; this is an annualised estimate. |
| SMA, EMA, bands | Simple trailing mean. EMA starts with the first full window average and uses 2/(n+1). Bands are SMA20 ± two population standard deviations of 20 closes. |
| RSI / ATR | 14-period Wilder smoothing from a simple 14-change seed. Flat input has undefined RSI. ATR uses max(high−low, absolute gaps to prior close); first range uses the first bar's open. ATR is absent on reference fixings. |
| MACD | EMA12 minus EMA26, signal EMA9 of valid MACD values. Warm-up values stay missing. |
| Correlation | Pearson coefficient and sample covariance of simple returns for identical start/end observation dates. Same asset class only; no fill-forward. |
| Strategy | A close above a trailing SMA signals the next open. Own the long leg until the following open, charge all-in one-way costs on switches and final liquidation. Cash return zero. Buy-and-hold uses the same execution horizon and two costs. Drawdown is sampled at execution prices and final exit. No shorting or dividends. Missing market depth and surviving-asset selection limit realism. |
| Fixed income | Coupon-date valuation, level periodic coupon, final principal. Discount each payment at nominal yield / frequency. Macaulay duration weights discounted payment times; modified duration divides by one plus periodic yield. Convexity uses the second derivative of price. DV01 is the magnitude of first-order price loss per bp. No settlement accrual, callable structure or default risk. |
| Option model | European Black–Scholes with constant vol, annual continuously compounded rate and no dividends. Outputs price per underlying unit, call and put deltas. |
| DCF | End-year unlevered FCF grows at the user's forecast rate, discounted by WACC. Terminal value is final forecast FCF × (1+g)/(WACC−g). Equity equals enterprise value minus net debt. |
| Ledger | Buy adds units and fee-inclusive cost. Sell removes proportional weighted cost and realises net proceeds less removed cost. Manual marks price current holdings; incomplete same-date coverage suppresses aggregates. |

## Extension procedure

Add verified official source details to PROVIDERS.md. Register identity, venue, currency/units, cadence, URL and refresh policy. Decode actual payloads, validate series identity and partial/missing data, and add isolated tests. Distinguish fiscal period from filing date, contract maturity from continuous series, benchmark from trade and adjusted from unadjusted history. Run the live audit and exercise actual UI paths. A source unavailable to the developer stays marked unverified.

New tables should use a transactional migration and preserve all existing primary keys. Build UI functions only after the underlying operation is testable. Before enabling external hosting, replace the local trust model and verify authentication, authorisation, TLS, rate limits and backups. Deployment does not require the originating chat environment.
