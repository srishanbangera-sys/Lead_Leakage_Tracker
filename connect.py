"""Interactive local integration launcher. Never write secrets to Relay or Git."""
import getpass
import argparse
import json
import os
import re
import smtplib
import socket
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


def find_client(directory):
    """Only auto-select a single downloaded Desktop OAuth client."""
    clients = []
    for path in directory.glob("client_secret*.json"):
        try:
            if path.is_symlink() or path.stat().st_size > 65536:
                continue
            cfg = json.loads(path.read_text(encoding="utf-8"))["installed"]
            if (cfg.get("auth_uri") == "https://accounts.google.com/o/oauth2/auth"
                    and cfg.get("token_uri") == "https://oauth2.googleapis.com/token"
                    and cfg.get("client_id", "").endswith(".apps.googleusercontent.com")
                    and cfg.get("client_secret")):
                clients.append(path)
        except (AttributeError, KeyError, TypeError, ValueError, OSError):
            continue
    return clients[0] if len(clients) == 1 else None


def connect_sheet(path, link=None):
    from google_auth_oauthlib.flow import InstalledAppFlow

    sheet_id = parse_sheet(link or input("Paste your sample Google Sheet link: "))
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
    return data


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


def pick_port(host, preferred):
    for candidate in (preferred, 8080, *range(preferred + 1, preferred + 20)):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            try:
                sock.bind((host, candidate))
                return candidate
            except OSError:
                continue
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind((host, 0))
        return sock.getsockname()[1]


def main():
    import uvicorn

    parser = argparse.ArgumentParser()
    parser.add_argument("--sheet", help="URL or ID of your sample Sheet")
    parser.add_argument("--gmail", help="Your own Gmail address")
    parser.add_argument("--port", type=int, default=int(os.getenv("PORT", "8000")), help="Local server port")
    args = parser.parse_args()
    local_mail()
    os.environ.pop("LEADS_SHEET_ID", None)
    print("Relay • local setup. Keep this terminal private. Press Enter to skip a connection.")
    path = find_client(Path.home() / "Downloads") if args.sheet else None
    if path:
        print("Found one Google Desktop client in Downloads.")
    else:
        path = input("Google Desktop OAuth JSON path for the sample Sheet: ").strip().strip("'\"")
    if path:
        try:
            data = connect_sheet(Path(path).expanduser(), args.sheet)
            if args.sheet:
                app.initialize()
                result = app.import_rows(data)
                print(f"Google Sheets connected. {result['added']} new leads, {result['skipped']} already saved.")
            else:
                print("Sheet verified. Use Import leads → Import from Google Sheets to add the records.")
        except ModuleNotFoundError:
            print("Sheets libraries not installed. Run: python -m pip install -r requirements-sheets.txt")
        except Exception as exc:
            print(f"Sheets unavailable ({type(exc).__name__}). Check the desktop client, access and API. CSV is still available.")
    address = args.gmail or input("Your Gmail address for self-delivery only: ").strip()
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
    port = pick_port("127.0.0.1", args.port)
    if port != args.port:
        print(f"Port {args.port} is already in use; using http://127.0.0.1:{port} instead.")
    print(f"Delivery: {app.CHANNEL}. Open http://127.0.0.1:{port}")
    uvicorn.run(app.api, host="127.0.0.1", port=port)


if __name__ == "__main__":
    if not sys.stdin.isatty():
        raise SystemExit("Run python connect.py from a private interactive terminal.")
    main()
