"""Read-only Google Sheets intake. Credentials never come from the browser."""
import csv
import io
import os
import re


session_credentials = None


def as_csv(values):
    if not values or len(values) > 1001:
        raise ValueError("Expected a header and at most 1,000 data rows.")
    out = io.StringIO()
    writer = csv.writer(out)
    for row in values:
        writer.writerow(row + [""] * (6 - len(row)))
    return out.getvalue()


def fetch_csv(credentials=None, sheet_id=None):
    import google.auth
    from google.auth.transport.requests import AuthorizedSession

    sheet_id = sheet_id or os.environ["LEADS_SHEET_ID"]
    if not re.fullmatch(r"[A-Za-z0-9_-]+", sheet_id):
        raise ValueError("Invalid sheet ID")
    creds = credentials or session_credentials
    if creds is None:
        creds, _ = google.auth.default(scopes=["https://www.googleapis.com/auth/spreadsheets.readonly"])
    with AuthorizedSession(creds) as session:
        response = session.get(
            f"https://sheets.googleapis.com/v4/spreadsheets/{sheet_id}/values/Leads!A1:F1002",
            timeout=10)
        response.raise_for_status()
        return as_csv(response.json().get("values", []))
