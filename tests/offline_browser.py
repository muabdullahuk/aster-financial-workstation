"""Exercise the local application in Chrome with isolated state and no live feeds."""
import os
from pathlib import Path
import shutil
import sys
from tempfile import TemporaryDirectory
from threading import Thread

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def check(server, exercise):
    origin = f"http://127.0.0.1:{server.server_port}"
    Thread(target=server.serve_forever, daemon=True).start()
    try:
        with sync_playwright() as pw:
            chrome = os.environ.get("CHROMIUM") or shutil.which("google-chrome")
            browser = pw.chromium.launch(executable_path=chrome)
            page = browser.new_page(viewport={"width": 1366, "height": 900})
            page.set_default_timeout(10000)
            errors = []
            page.on("pageerror", lambda err: errors.append(str(err)))
            page.route("**/*", lambda route: route.continue_()
                       if route.request.url.startswith(origin + "/") else route.abort())
            page.goto(origin)
            exercise(page)
            assert not errors, errors
            print("Browser checks passed", browser.version)
            browser.close()
    finally:
        server.shutdown()
        server.server_close()


def exercise(page):
    def command(key, heading):
        page.locator("#cmd").fill(key)
        page.locator("#cmd").press("Enter")
        page.get_by_role("heading", name=heading, exact=True).first.wait_for()

    page.get_by_role("heading", name="Market overview", exact=True).first.wait_for()
    command("OPTIONS", "Valuation models")
    for key, value in dict(s=100, k=100, t=1, r=0.05, sigma=0.2).items():
        page.locator(f"#model [name={key}]").fill(str(value))
    page.locator("#model button").click()
    page.get_by_text("10.450584", exact=True).wait_for()
    command("PORT", "Portfolio ledger")
    for key, value in dict(symbol="TEST", quantity=2, price=100, fee=1).items():
        page.locator(f"#entry [name={key}]").fill(str(value))
    page.locator("#entry button").click()
    page.get_by_text("100.5", exact=True).first.wait_for()
    page.reload()
    page.wait_for_function("document.getElementById('connection').textContent.includes('SERIES RETRIEVED')")
    command("PORT", "Portfolio ledger")
    page.get_by_text("100.5", exact=True).first.wait_for()
    command("HEALTH", "System health")
    command("HELP", "Command directory")


if __name__ == "__main__":
    with TemporaryDirectory() as state:
        os.environ["ASTER_STATE"] = state
        import app
        import engine

        engine.init()
        server = app.LocalServer(("127.0.0.1", 0), app.Handler)
        app.PORT = server.server_port
        check(server, exercise)
