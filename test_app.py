import os
import tempfile
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

import app


class WorkspaceTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        config = patch.multiple(app, DB=temp.name + "/db", SMTP=None, CHANNEL="Test inbox")
        config.start()
        self.addCleanup(config.stop)
        app.initialize()
        app.api.state.error = ""
        self.c = TestClient(app.api, headers={"X-Tracker": "1"})
        self.addCleanup(self.c.close)

    def state(self):
        return self.c.get("/state").json()

    def lead(self, key):
        return next(l for l in self.state()["leads"] if l["lead_id"] == key)

    def edit(self, lead, action):
        version = "|".join([lead["status"], lead["last_contacted_at"] or "", lead["owner"]])
        return self.c.post("/update", json=dict(id=lead["lead_id"], owner="Sam",
                           version=version, action=action))

    def test_assets(self):
        for path in ("/", "/assets/ui.js", "/assets/style.css"):
            self.assertEqual(self.c.get(path).status_code, 200)

    def test_follow_up(self):
        key = self.c.post("/leads", json=dict(name="Sample", owner="", age=72)).json()["id"]
        lead = self.lead(key)
        self.assertEqual(lead["result"], "Overdue")
        self.assertEqual(self.edit(lead, "Contacted").status_code, 200)
        self.assertEqual(self.edit(lead, "Lost").status_code, 409)
        self.assertEqual(self.lead(key)["result"], "On track")
        self.assertEqual(self.edit(self.lead(key), "Won").status_code, 200)
        app.initialize()
        self.assertEqual(self.lead(key)["result"], "Closed")
        self.assertEqual(self.edit(self.lead(key), "Reopen").status_code, 200)
        self.assertEqual(self.lead(key)["result"], "On track")

    def test_reminders(self):
        self.assertEqual(self.c.post("/scan").json()["count"], 5)
        app.initialize()
        self.assertEqual(app.scan(), (0, ""))
        self.assertEqual(len(self.state()["messages"]), 5)
        self.assertNotIn("Sahyadri", str(self.state()["messages"]))

    def test_smtp_failure_and_retry(self):
        with patch.object(app, "SMTP", "example.invalid"), patch.object(app, "send") as send:
            send.side_effect = OSError()
            self.assertTrue(app.scan()[1])
            self.assertFalse(self.state()["messages"])
            send.side_effect = None
            self.assertEqual(app.scan(), (5, ""))

    def test_mail_route(self):
        with patch.dict(os.environ, SMTP_FROM="a@example.org", TEST_INBOX="test@example.org",
                        SMTP_USER="test", SMTP_PASSWORD="dummy", SMTP_PORT="587"), \
                patch("app.smtplib.SMTP") as smtp:
            app.send("test", "demo")
            client = smtp.return_value.__enter__.return_value
            client.starttls.assert_called_once()
            self.assertEqual(client.send_message.call_args.args[0]["To"], "test@example.org")

    def test_window_and_export(self):
        self.assertEqual(self.c.post("/settings?hours=0").status_code, 422)
        self.assertIn("L-1001", self.c.get("/report?owner=Asha").text)
        self.assertNotIn("L-1003", self.c.get("/report?owner=Asha").text)
        self.c.post("/settings?hours=720")
        self.assertEqual(len(self.c.get("/report").text.splitlines()), 1)

    def test_sheet(self):
        data = (app.ROOT / "sample_leads.csv").read_bytes().replace(b"L-", b"S-")
        self.assertEqual(self.c.post("/import", content=data+b"bad,row").status_code, 422)
        self.assertEqual(self.c.post("/import", content=data).json()["added"], 10)
        self.assertEqual(self.c.post("/import", content=data).json()["skipped"], 10)

    def test_invalid(self):
        self.assertEqual(self.c.post("/leads", json=dict(name=" ",owner="",age=0)).status_code,422)
        self.assertEqual(TestClient(app.api).post("/scan").status_code,403)

    def test_direct_sheet(self):
        import csv
        with (app.ROOT / "sheet_sample.csv").open() as f:
            rows = [r if r[-1] else r[:-1] for r in csv.reader(f)]
        with patch("sheets.fetch_csv", return_value=app.sheets.as_csv(rows)):
            self.assertEqual(self.c.post("/sheet").json()["added"], 10)
            self.assertEqual(self.c.post("/sheet").json()["skipped"], 10)
        with patch("sheets.fetch_csv", side_effect=PermissionError):
            self.assertEqual(self.c.post("/sheet").status_code, 502)

    def test_landing_and_workspace(self):
        landing = self.c.get("/").text
        self.assertIn("Every lead deserves", landing)
        self.assertNotIn("login", landing.lower())
        self.assertIn('href="/workspace"', landing)
        self.assertIn('href="/workspace#reports"', landing)
        self.assertIn('id="rows"', self.c.get("/workspace").text)
        for asset in ("landing.css", "mark.svg"):
            self.assertEqual(self.c.get("/assets/" + asset).status_code, 200)

    def test_gmail_self_only(self):
        import connect
        with patch.dict(os.environ, TEST_INBOX="other@example.invalid"), \
                patch("connect.smtplib.SMTP") as smtp:
            connect.gmail("Me@gmail.com", "abcd efgh ijkl mnop")
            client = smtp.return_value.__enter__.return_value
            client.starttls.assert_called_once()
            client.login.assert_called_once_with("me@gmail.com", "abcdefghijklmnop")
            client.send_message.assert_not_called()
            self.assertEqual(os.environ["TEST_INBOX"], "me@gmail.com")
            self.assertEqual(os.environ["SMTP_FROM"], "me@gmail.com")
            connect.local_mail()
            self.assertIsNone(app.SMTP)
            self.assertNotIn("SMTP_PASSWORD", os.environ)

    def test_bad_credentials(self):
        import connect
        with self.assertRaises(ValueError):
            connect.gmail("me@gmail.com", "short")
        with self.assertRaises(ValueError):
            connect.gmail("me@gmail.com, other@example.org", "abcdefghijklmnop")

    def test_sheet_link(self):
        from connect import parse_sheet
        self.assertEqual(parse_sheet("https://docs.google.com/spreadsheets/d/abc-123/edit?usp=drivesdk"), "abc-123")
        with self.assertRaises(ValueError):
            parse_sheet("https://example.invalid/abc")

    def test_detect_desktop_client(self):
        import connect
        import json
        from pathlib import Path
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            path = root / "client_secret_test.json"
            path.write_text('{"web": {}}')
            self.assertIsNone(connect.find_client(root))
            path.write_text(json.dumps({"installed": {
                "auth_uri": "https://accounts.google.com/o/oauth2/auth",
                "token_uri": "https://oauth2.googleapis.com/token",
                "client_id": "fixture.apps.googleusercontent.com",
                "client_secret": "fixture"
            }}))
            self.assertEqual(connect.find_client(root), path)
            (root / "client_secret_copy.json").write_text(path.read_text())
            self.assertIsNone(connect.find_client(root))

    def test_quick_start(self):
        import connect
        with patch.dict(os.environ), patch("sys.argv", ["connect.py", "--sheet", "example"]), \
                patch("connect.find_client", return_value="fixture.json"), \
                patch("connect.connect_sheet", return_value=(app.ROOT / "sheet_sample.csv").read_text()), \
                patch("builtins.input", return_value=""), patch("uvicorn.run") as server:
            connect.main()
            server.assert_called_once()
            self.assertEqual(len(self.state()["leads"]), 20)
            self.assertIsNone(app.SMTP)
