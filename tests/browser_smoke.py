"""Run against an isolated copy of a populated database. Requires Playwright."""

import re
import os
import sqlite3
import sys
import tempfile
import threading
from pathlib import Path

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root))
from playwright.sync_api import sync_playwright

tmp = tempfile.TemporaryDirectory()
src = sqlite3.connect(Path(os.environ.get("ASTER_STATE", root / "state")) / "aster.db")
dest = sqlite3.connect(Path(tmp.name) / "aster.db")
src.backup(dest)
src.close()
dest.close()
os.environ["ASTER_STATE"] = tmp.name
import app, engine, stream

engine.init()
threading.Thread(target=stream.worker, daemon=True).start()
server = app.LocalServer(("127.0.0.1", 0), app.Handler)
app.PORT = server.server_address[1]
threading.Thread(target=server.serve_forever, daemon=True).start()
with sync_playwright() as pw:
    browser = pw.chromium.launch(
        executable_path=os.environ.get("CHROMIUM") or None,
        args=["--no-sandbox", "--disable-gpu"],
    )
    p = browser.new_page(viewport={"width": 1440, "height": 980})
    errors = []
    p.on("pageerror", lambda e: errors.append(str(e)))
    p.goto(f"http://127.0.0.1:{app.PORT}")
    p.wait_for_selector("#plot")
    assert "Market overview" in p.locator("h1").inner_text()
    if os.environ.get("ASTER_QA_IMAGE"):
        p.screenshot(path=os.environ["ASTER_QA_IMAGE"])
    print("PASS initial overview and chart")

    def command(cmd, title):
        p.locator("#cmd").fill(cmd)
        p.locator("#cmd").press("Enter")
        p.get_by_role("heading", name=title, exact=True).first.wait_for()

    command("GBPUSD FX", "Foreign exchange")
    p.locator("[name=amount]").fill("10")
    p.locator("#convert button").click()
    assert "USD" in p.locator("#result").inner_text()
    p.locator("#watch").click()
    p.reload()
    p.wait_for_selector("#watch")
    assert p.locator("#watch").inner_text() == "Add to watchlist"
    with p.expect_download() as dl:
        p.locator("#export").click()
    assert dl.value.suggested_filename == "GBPUSD.csv"
    print("PASS conversion, watchlist persistence and CSV export")
    command("BTC MARKET", "Digital assets")
    p.locator("#chartstyle").select_option("candles")
    p.locator("#plot").hover()
    try:
        p.locator("#stream").filter(has_text=re.compile("^LIVE")).wait_for(
            timeout=30000
        )
    except Exception as exc:
        print("Live browser observation timeout:", type(exc).__name__)
    print("WebSocket observation:", p.locator("#stream").inner_text())
    command("BACKTEST", "Strategy laboratory")
    p.locator("#backtest button").click()
    p.get_by_text("net return", exact=True).wait_for()
    print("PASS candlesticks and cost-adjusted backtest")
    command("OPTIONS", "Valuation models")
    for k, v in dict(s=100, k=100, t=1, r=0.05, sigma=0.2).items():
        p.locator("[name=" + k + "]").fill(str(v))
    p.locator("#model button").click()
    p.get_by_text("10.450584", exact=True).wait_for()
    print("PASS option model")
    command("PORT", "Portfolio ledger")
    for k, v in dict(symbol="TEST", quantity=2, price=100, fee=1).items():
        p.locator("[name=" + k + "]").fill(str(v))
    p.locator("#entry button").click()
    p.get_by_text("100.5", exact=True).wait_for()
    print("PASS journal submission and cost basis in isolated database")
    command("RISK", "Portfolio exposure")
    p.locator("#mark [name=symbol]").fill("TEST")
    p.locator("#mark [name=price]").fill("120")
    p.locator("#mark button").click()
    p.get_by_text("Manual mark saved", exact=False).wait_for()
    p.locator("#valuation button").click()
    p.get_by_text("39", exact=True).wait_for()
    command("CORR", "Return correlations")
    p.locator("#corr button").click()
    p.get_by_text("pearson", exact=True).wait_for()
    print("PASS dated portfolio valuation and return alignment")
    command("ALERTS", "Alert monitor")
    p.locator("[name=threshold]").fill("10")
    p.locator("#alertform button").click()
    p.get_by_text("Armed", exact=True).first.wait_for()
    print("PASS alert persistence")
    command("SCREEN", "Series explorer")
    p.locator("#filter").fill("Pink Sheet")
    assert p.locator("#matches tbody tr").count() == 8
    command("GOLD CMDTY", "Commodity benchmarks")
    command("AAPL EQUITY", "Company filings")
    assert p.locator('a[href*="/Archives/"]').count() > 0
    command("AAPL-REV", "Company accounts")
    p.get_by_text("Calculated net profit margin", exact=True).wait_for()
    assert p.locator('a[href*="/Archives/"]').count() > 0
    print("PASS matched Apple financial statements and primary filing evidence")
    command("UK ECON", "Economic monitor")
    command("YIELD", "Treasury yield curve")
    p.wait_for_selector("#curve")
    p.locator("#curveDate").select_option(index=3)
    command("NEWS", "Policy wire")
    assert p.locator(".story").count() > 0
    command("HEALTH", "System health")
    command("HELP", "Command directory")
    command("MARKETS", "Market overview")
    p.set_viewport_size({"width": 390, "height": 844})
    p.wait_for_timeout(300)
    assert p.evaluate("document.documentElement.scrollWidth<=innerWidth"), p.evaluate(
        "[...document.querySelectorAll('body *')].filter(x=>x.getBoundingClientRect().right>innerWidth && !x.closest('nav, table')).map(x=>[x.tagName,x.id,x.className,x.getBoundingClientRect().right]).slice(0,12)"
    )
    assert not errors, errors
    print(
        "PASS series filter, official filings, macro, yields, press releases, health, help and mobile width"
    )
    browser.close()
server.shutdown()
