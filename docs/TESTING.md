# Verification • 25 November 2026

| Check | Observed result | Limits |
|---|---|---|
| Isolated Python suite | 26 passed, zero failures, zero skips. See test-output.txt for individual results. Covers closed-form valuations, finite-difference bond sensitivities, P&L, idempotent ledger, rollback, marks, sample alignment, model-source rejection, feed validation and stale fallback. | Synthetic inputs exist only in tests. |
| Official-source ingestion | 35/35 catalogue entries passed retrieval and chronological snapshot checks in a fresh temporary database. BTCUSDT REST returned 12 venue-stamped trades. | Timestamped historical observations can be much older than retrieval. No uptime guarantee. |
| Backend WebSocket | Three of three pairs received fresh exchange trades; see stream-output.txt for event milliseconds and observed age. | Direct browser WSS did not deliver a verified trade here. A local backend relay was added and tested. |
| Browser | Chromium smoke workflows passed, including live BTC relay display, authentic chart, CSV download, FX conversion, saved watchlist, candle control, strategy run, portfolio journal/valuation, correlation, options, alerts, Apple statement/net-margin evidence, commodity/SEC/macro/Fed pages and mobile width. | Chromium on Linux; Windows, macOS, ChromeOS, touch and assistive technology require device testing. |
| Performance | Fresh fetch of 35 items completed in 27.17 s. Thirty cached full-directory assemblies took 13.2 ms median and 17.6 ms p95 against a 250 ms server-side objective. | Excludes HTTP/browser rendering. Build-host measurement, sensitive to upstream conditions. |
| Native deployment | Served over loopback and exercised with real HTTP and browser requests. | Docker build/start and hosted remote deployment untested. |
| Local AI | Unconfigured model and invalid returned references handled in isolated tests. | No real local model call verified. Model quality and retrieval relevance untested. |
| Security | Tested Host rejection, missing token, invalid model payload and unknown resources. | No external assessment, multi-user certification or prolonged load/soak test. |

The test audit preserves SHA-256 prefixes of normalised records for the specific fetch. Providers publish revisions; future hashes and counts may legitimately differ. The HTML workstation does not ship captured test numbers as current prices.

## Reproduce

From the Aster directory:

```bash
python3 -m unittest discover -s tests -v
python3 tests/audit_live.py
python3 tests/audit_stream.py
```

The live audits require network access. For browser QA, populate a local state cache by running app.py until HEALTH shows the sources retrieved. Stop it, install Playwright in a test environment and run:

```bash
python3 -m pip install playwright
python3 -m playwright install chromium
python3 tests/browser_smoke.py
```

Set CHROMIUM to use an already-installed compatible executable. The browser test copies the database into a temporary directory and submits its test transactions there. Run against a newly populated, non-personal cache for predictable starting preferences and holdings. The test reports the observed stream status explicitly. CI configuration runs the local deterministic suite; network audits are separate.

## Current automated checks

The core workflow uses Chrome with a new database, then checks Docker Compose configuration and an isolated image with external networking disabled. The browser test skips provider workers. The container test verifies database initialisation under the image's non-root account.

Run **Live provider verification** manually to check remote services. It creates disposable state and runs the REST and stream tests independently of normal commits. Results describe access from the runner at the recorded time. A blocked venue or unavailable upstream service still fails the live check. A successful offline suite does not establish that a price is current.
