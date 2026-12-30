# Aster Financial Workstation

Aster is a local Python and SQLite application for valuing securities, recording trades and studying market data. The desk keeps the observation date, retrieval time and source with each series. This matters when a freshly downloaded observation is already several months old.

## Check a valuation offline

![Aster calculating a European call and put from the same five inputs](docs/example.png)

Enter `OPTIONS` and set the spot and strike to 100, time to one year, the continuously compounded rate to 0.05 and annual volatility to 0.20. With zero dividends the call is **10.450584** and the put is **5.573526**. Their difference, 4.877058, agrees to six decimal places with 100 − 100 × exp(−0.05).

The [offline browser test](tests/offline_browser.py) also books two fictional units at 100 with a total fee of 1. It checks that the average cost of 100.50 survives a page reload. The test runs against a temporary database with network feeds disabled. [Provider checks](docs/TESTING.md) are separate.

## Launch

From the repository root, run the following in a terminal. If port 8765 is occupied, run `ASTER_PORT=8766 python app.py` in a Linux shell and open `http://127.0.0.1:8766`.

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python app.py
```

The default address is **http://127.0.0.1:8765**. Use Python 3.11 or newer. On Windows, create the environment with `py -3 -m venv .venv`, then run `.venv\Scripts\python -m pip install -r requirements.txt` and `.venv\Scripts\python app.py`. On a Chromebook, run the Linux commands in its Linux development environment. No key, subscription, cloud service or user account is required for the standard desk. Python can run the application without installing the relay dependency; other feeds and the direct browser socket still operate. First launch retrieves the publisher data. Leave the server running while using the terminal.

## Try the desk

| Enter | Result |
|---|---|
| BTC MARKET | Live venue-stamped trades, separately labelled REST trades, completed Binance candles and technical readings. |
| GBPUSD FX | Daily ECB cross-rate, historical chart, volatility, drawdown and dated conversion. |
| AAPL EQUITY | SEC filings and reported accounts. Open revenue, net income or assets to inspect fiscal periods and accession evidence. |
| HSBA EQUITY | HSBC Holdings registrant disclosures through SEC EDGAR. |
| GOLD CMDTY | Monthly World Bank benchmark in USD per troy ounce. |
| UK ECON | UK consumer price inflation. Switch to GDP or another covered economy. |
| YIELD | US par curve, selectable historical comparison, maturity table and 10-year history. |
| NEWS | Search dated Federal Reserve releases and open the original publisher. |
| QUANT / CORR | Cost-adjusted next-open SMA strategy or common-interval return correlation. |
| MODELS | European options, DCF or fixed-rate bond pricing and sensitivities. |
| PORT / RISK | Maintain separate books, import transactions, record dated marks and inspect holdings exposure. |
| ALERTS / HEALTH | Configure daily thresholds or inspect per-feed retrieval status and worker heartbeat. |

Press **/** to focus the command line. Click a symbol to investigate it. Watchlist membership is managed with **Add to watchlist**. Dates, units, venue, source and retrieval status accompany market observations. No brokerage connection or order execution is present.

## Verification and ownership

The archived November 2026 integration audit records the original release tests. Feed availability can change. **35 catalogue feeds** passed the clean ingestion audit. Live WebSocket events were independently observed for three spot pairs. [Detailed test results](docs/TESTING.md) · [Live data audit](docs/LIVE-AUDIT.md) · [Stream receipts](docs/stream-output.txt).

Run the following checks before enabling network feeds. They exercise accounting, model calculations, stale data handling, stream deduplication and API input validation. They do not establish current provider availability.

```bash
python -m unittest discover -s tests -v
node --check web/app.js
```

Keep databases, portfolio records and credentials outside Git. See [scope and acceptance checks](docs/REQUIREMENTS.md).

## Documentation

- [User manual, installation, API, backup, security and troubleshooting](docs/OPERATIONS.md)
- [Architecture, database design and financial calculations](docs/ARCHITECTURE.md)
- [Data-provider matrix, access restrictions and cost tiers](docs/PROVIDERS.md)
- [Full scope, module status, limitations and next implementation steps](docs/STATUS.md)
- [Testing and reproducibility](docs/TESTING.md)
- [Software licence](LICENSE) · [Third-party notices](docs/NOTICES.md)

Local source is MIT licensed. Provider information remains subject to its original terms. Optional integrations require separate verification and, where applicable, entitlements. No purchases or public deployment were made.

## Offline browser check

With Playwright and Chrome installed, run `python tests/offline_browser.py`. Set CHROMIUM to the executable path if Chrome is outside the default search path. The test creates a temporary ledger and launches the local service without provider workers. It checks the option calculator, a fictional purchase including its fee, persistence after a reload, and navigation to health and help. This check makes no claim about live feed availability.
