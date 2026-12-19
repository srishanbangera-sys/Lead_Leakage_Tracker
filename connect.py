"""Interactive local integration launcher. Never write secrets to Relay or Git."""
import getpass
import os
import re
import smtplib
import ssl
import sys
import warnings
from pathlib import Path

import app
import sheets


def yes(question):
    return input(question + " [y/N] ").strip().lower() == "y"


def parse_sheet(value):
    value = value.strip()
    prefix = "https://docs.google.com/spreadsheets/d/"
    if value.startswith(prefix):
        value = value[len(prefix):].split("/")[0].split("?")[0]
    if not re.fullmatch(r"[A-Za-z0-9_-]+", value):
        raise ValueError("Use a Google Sheets URL or spreadsheet ID")
    return value


def connect_sheet(path):
    from google_auth_oauthlib.flow import InstalledAppFlow

    sheet_id = parse_sheet(input("Paste your sample Google Sheet link: "))
    flow = InstalledAppFlow.from_client_secrets_file(
        str(path), scopes=["https://www.googleapis.com/auth/spreadsheets.readonly"])
    creds = flow.run_local_server(host="127.0.0.1", port=0, authorization_prompt_message="Approve Sheets read access in your browser.")
    data = sheets.fetch_csv(creds, sheet_id)

    rows, error = app.t.read_csv(data)
    if error or not rows:
        raise ValueError("No lead data")
    result = app.t.analyze_leads(rows, now=app.now())
    if result.issues:
        raise ValueError("Invalid lead data")
    os.environ["LEADS_SHEET_ID"] = sheet_id
    sheets.session_credentials = creds
    return len(rows)


def gmail(address, password):
    address = address.strip().lower()
    if not re.fullmatch(r"[a-z0-9._+-]+@gmail\.com", address):
        raise ValueError("Use a Gmail address.")
    password = password.replace(" ", "")
    if len(password) != 16 or not password.isascii():
        raise ValueError("Use a 16-character app password.")
    with smtplib.SMTP("smtp.gmail.com", 587, timeout=12) as client:
        client.starttls(context=ssl.create_default_context())
        client.login(address, password)
    os.environ.update(SMTP_HOST="smtp.gmail.com", SMTP_PORT="587", SMTP_FROM=address,
                      SMTP_USER=address, SMTP_PASSWORD=password, TEST_INBOX=address)
    app.SMTP = "smtp.gmail.com"
    app.CHANNEL = "SMTP"


def local_mail():
    app.SMTP = None
    app.CHANNEL = "Test inbox"
    for key in ("SMTP_HOST", "SMTP_FROM", "SMTP_USER", "SMTP_PASSWORD", "TEST_INBOX"):
        os.environ.pop(key, None)


def main():
    import uvicorn

    local_mail()
    os.environ.pop("LEADS_SHEET_ID", None)
    print("Relay • local setup. Keep this terminal private. Press Enter to skip a connection.")
    path = input("Google Desktop OAuth JSON path for the sample Sheet: ").strip().strip('"')
    if path:
        try:
            count = connect_sheet(Path(path).expanduser())
            print(f"Read {count} leads. Use Import leads → Import from Google Sheets to add them.")
        except Exception as exc:
            print(f"Sheets unavailable ({type(exc).__name__}). Check the desktop client, access and API. CSV is still available.")
    address = input("Your Gmail address for self-delivery only: ").strip()
    if address:
        try:
            with warnings.catch_warnings():
                warnings.simplefilter("error", getpass.GetPassWarning)
                gmail(address, getpass.getpass("Gmail app password (hidden): "))
            print("SMTP authentication succeeded.")
            if yes("Send one test email to your own Gmail now?"):
                app.send("Relay connection check", "Your test mailbox accepted this Relay connection check.")
                print("Gmail accepted the test message. Check your mailbox.")
            app.initialize()
            with app.transaction() as db:
                pending = len(app.pending(db))
            if not yes(f"Enable automatic self-reminders? {pending} pending now, then one per new overdue deadline during this run."):
                local_mail()
        except (OSError, ValueError, smtplib.SMTPException, getpass.GetPassWarning):
            local_mail()
            print("Gmail setup stopped. Check your app password, network and Gmail settings. Using the local inbox.")
    print(f"Delivery: {app.CHANNEL}. Open http://127.0.0.1:8000")
    uvicorn.run(app.api, host="127.0.0.1", port=8000)


if __name__ == "__main__":
    if not sys.stdin.isatty():
        raise SystemExit("Run python connect.py from a private interactive terminal.")
    main()
