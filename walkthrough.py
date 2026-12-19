"""Exercise the local app with a fresh database and record the browser."""
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from urllib.request import urlopen

from playwright.sync_api import sync_playwright, expect


def run(browser):
    mobile = browser.new_page(viewport={"width": 375, "height": 812})
    mobile.goto("http://127.0.0.1:8063")
    assert mobile.evaluate("document.documentElement.scrollWidth <= innerWidth")
    mobile.screenshot(path="demo/landing-mobile.png", full_page=True)
    mobile.locator(".buttons .pill").click()
    expect(mobile.locator(".stat")).to_have_count(4)
    assert mobile.evaluate("document.documentElement.scrollWidth <= innerWidth")
    mobile.screenshot(path="demo/mobile.png", full_page=True)
    mobile.close()
    ctx = browser.new_context(viewport={"width": 1360, "height": 850},
                              record_video_dir="demo", record_video_size={"width": 1360, "height": 850})
    page = ctx.new_page()
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.set_default_timeout(6000)
    start = time.monotonic()
    page.goto("http://127.0.0.1:8063")
    page.screenshot(path="demo/landing.png", full_page=True)
    page.wait_for_timeout(3500)
    page.locator(".buttons .pill").click()
    find = page.locator

    def step(seconds, control=None):
        # Pace the screen recording. Assertions below check actual UI state.
        page.wait_for_timeout(max(0, (start + seconds - time.monotonic()) * 1000))
        if control:
            find(control).click()

    expect(find(".stat b")).to_have_text(["10", "5", "3", "2"])
    page.screenshot(path="demo/overview.png")
    step(6, '[data-filter="Overdue"]')
    expect(find("tbody tr")).to_have_count(5)
    step(12)
    find("#owner").select_option("Asha")
    expect(find("tbody tr")).to_have_count(2)
    step(17, "#add")
    step(20)
    find('[name="name"]').press_sequentially("Harbour Studio", delay=110)
    find('[name="owner"]').fill("Asha")
    step(25)
    find('[name="age"]').fill("144")
    step(29, "#submit")
    expect(find("tbody tr").first).to_contain_text("Harbour Studio")
    step(35, '[data-page="Reports"]')
    step(43)
    with page.expect_download() as download:
        find('a.btn').click()
    assert "Harbour Studio" in Path(download.value.path()).read_text()
    step(49, '[data-page="Reminders"]')
    step(62, "#scan")
    expect(find("#summary h2").filter(has_text="Harbour Studio")).to_have_count(1)
    step(68, '[data-page="Leads"]')
    find("#search").press_sequentially("Harbour", delay=160)
    step(74, "tbody .link")
    step(79)
    find('[name="action"]').select_option("Contacted")
    step(84, "#submit")
    expect(find("tbody .tag")).to_have_text("On track")
    step(91, '[data-page="Overview"]')
    expect(find(".stat b")).to_have_text(["11", "5", "4", "2"])
    step(99, "#import")
    find('input[type=file]').set_input_files({
        "name": "Leads.csv", "mimeType": "text/csv",
        "buffer": Path("sheet_sample.csv").read_bytes()})
    step(105, "#submit")
    expect(find("tbody tr")).to_have_count(21)
    step(112, '[data-page="Reports"]')
    step(120)
    ctx.close()
    page.video.save_as("demo/Relay.webm")
    page.video.delete()
    assert not errors, errors


if __name__ == "__main__":
    Path("demo").mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory() as folder:
        env = dict(os.environ, TRACKER_DB=folder + "/demo.db", SMTP_HOST="")
        server = subprocess.Popen([sys.executable, "-m", "uvicorn", "app:api", "--port", "8063"], env=env)
        try:
            for _ in range(60):
                try:
                    with urlopen("http://127.0.0.1:8063", timeout=1):
                        break
                except OSError:
                    time.sleep(0.1)
            with sync_playwright() as p:
                run(p.chromium.launch())
        finally:
            server.terminate()
            server.wait()
