"""Browser regressions. Run with python browser_checks.py [chrome]."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
from urllib.request import urlopen

from playwright.sync_api import expect, sync_playwright


def exercise(browser, url, width):
    t = browser.new_page(viewport=dict(width=width, height=850))
    errors = []
    t.on("pageerror", lambda error: errors.append(str(error)))
    t.set_default_timeout(6000)
    t.goto(url)
    assert t.evaluate("document.documentElement.scrollWidth <= innerWidth")
    t.click(".buttons .pill")
    t.wait_for_selector(".stat")
    assert t.evaluate("document.documentElement.scrollWidth <= innerWidth")
    name = f"Fixture & Studio {width}"
    t.click("#add")
    t.fill("[name=name]", name)
    t.fill("[name=age]", "144")
    t.fill("[name=owner]", "Sample")
    t.click("#submit")
    # Search immediately, without waiting for a second network response.
    t.fill("#search", name)
    expect(t.locator("tbody tr")).to_have_count(1)
    expect(t.locator("tbody .tag")).to_have_text("Overdue")
    t.click('[data-page="Reminders"]')
    t.click("#scan")
    item = t.locator("article").filter(has_text=name)
    expect(item).to_have_count(1)
    t.click("#scan")
    expect(item).to_have_count(1)
    t.click('[data-page="Leads"]')
    t.select_option("#owner", "Sample")
    t.fill("#search", name)
    for action, expected in [("Contacted", "On track"), ("Won", "Closed"),
                             ("Reopen", "On track"), ("Lost", "Closed")]:
        t.click("tbody .link")
        t.select_option("[name=action]", action)
        t.click("#submit")
        expect(t.locator("tbody .tag")).to_have_text(expected)
    t.click('[data-page="Reports"]')
    with t.expect_download() as download:
        t.click("a.btn")
    assert name not in Path(download.value.path()).read_text()
    t.click("#import")
    t.set_input_files("input[type=file]", dict(name="bad.csv", mimeType="text/csv", buffer=b"oops"))
    t.click("#submit")
    expect(t.locator("#warning")).to_contain_text("Missing")
    t.set_input_files("input[type=file]", "sheet_sample.csv")
    t.click("#submit")
    expect(t.locator("#toast")).to_contain_text("existing IDs skipped")
    t.click("#settings")
    t.fill("[name=hours]", "36")
    t.click("#submit")
    expect(t.locator("#settings")).to_contain_text("36 hours")
    t.reload()
    expect(t.locator("#settings")).to_contain_text("36 hours")
    assert not errors, errors
    t.close()
    print(width, "passed")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as folder:
        env = dict(os.environ, TRACKER_DB=folder + "/test.db", SMTP_HOST="", LEADS_SHEET_ID="")
        server = subprocess.Popen([sys.executable, "-m", "uvicorn", "app:api",
                                   "--port", "8068", "--log-level", "warning"], env=env)
        try:
            url = "http://127.0.0.1:8068"
            for _ in range(100):
                if server.poll() is not None:
                    raise RuntimeError("Test server exited")
                try:
                    with urlopen(url, timeout=1):
                        break
                except OSError:
                    time.sleep(.1)
            else:
                raise RuntimeError("Test server did not start")
            with sync_playwright() as p:
                browser = p.chromium.launch(channel=sys.argv[1] if len(sys.argv)>1 else None)
                for width in (375, 1360):
                    exercise(browser, url, width)
                browser.close()
        finally:
            server.terminate()
            server.wait()
