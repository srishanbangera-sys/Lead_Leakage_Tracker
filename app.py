"""Local sales workspace. Run with python app.py."""
import logging
import os
import smtplib
import sqlite3
import ssl
import threading
import uuid
from contextlib import asynccontextmanager, closing, contextmanager
from datetime import datetime, timezone, timedelta
from email.message import EmailMessage
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from starlette.middleware.trustedhost import TrustedHostMiddleware

import tracker as t
import sheets

ROOT = Path(__file__).resolve().parent
DB = os.getenv("TRACKER_DB", str(ROOT / "tracker.db"))
SMTP = os.getenv("SMTP_HOST")
CHANNEL = "SMTP" if SMTP else "Test inbox"


def now():
    return datetime.now(timezone.utc)


@contextmanager
def transaction():
    with closing(sqlite3.connect(DB, timeout=15)) as db, db:
        db.row_factory = sqlite3.Row
        db.execute("BEGIN IMMEDIATE")
        yield db


def insert(db, lead):
    db.execute("INSERT INTO leads VALUES(?,?,?,?,?,?)", (
        lead.lead_id, lead.lead_name, lead.owner, lead.status,
        lead.created_at.isoformat(),
        lead.last_contacted_at.isoformat() if lead.last_contacted_at else ""))


def initialize():
    with transaction() as db:
        db.execute("""CREATE TABLE IF NOT EXISTS leads(
            lead_id TEXT PRIMARY KEY, lead_name TEXT, owner TEXT,
            status TEXT, created_at TEXT, last_contacted_at TEXT)""")
        db.execute("""CREATE TABLE IF NOT EXISTS mail(
            event TEXT PRIMARY KEY, subject TEXT, body TEXT, sent TEXT, channel TEXT)""")
        db.execute("CREATE TABLE IF NOT EXISTS settings(hours INTEGER)")
        if not db.execute("SELECT 1 FROM settings").fetchone():
            db.execute("INSERT INTO settings VALUES(?)", (t.DEFAULT_FOLLOW_UP_HOURS,))
            rows, error = t.read_csv((ROOT / "sample_leads.csv").read_bytes())
            if error:
                raise ValueError(error)
            # Preserve the relative ages of the original fixture on first run.
            shift = now() - t.DEMO_NOW
            for row in rows:
                for key in ("created_at", "last_contacted_at"):
                    if row[key]:
                        row[key] = (t.parse_timestamp(row[key]) + shift).isoformat()
            for lead in t.analyze_leads(rows, now=now()).leads:
                insert(db, lead)


def window(db):
    return db.execute("SELECT hours FROM settings").fetchone()[0]


def analyze(db):
    rows = [dict(r) for r in db.execute("SELECT * FROM leads")]
    return t.analyze_leads(rows, window_hours=window(db), now=now()).leads


def send(subject, body):
    message = EmailMessage()
    message["Subject"] = subject
    message["From"] = os.environ["SMTP_FROM"]
    message["To"] = os.environ["TEST_INBOX"]
    message.set_content(body)
    with smtplib.SMTP(SMTP, int(os.getenv("SMTP_PORT", "587")), timeout=6) as client:
        client.starttls(context=ssl.create_default_context())
        if os.getenv("SMTP_USER"):
            client.login(os.environ["SMTP_USER"], os.environ["SMTP_PASSWORD"])
        client.send_message(message)


def pending(db):
    recorded = {row[0] for row in db.execute("SELECT event FROM mail")}
    result = []
    for lead in analyze(db):
        if lead.result == t.OVERDUE:
            event = f"{CHANNEL}:{lead.lead_id}:{lead.due_at.isoformat()}"
            if event not in recorded:
                result.append((event, lead))
    return result


def scan():
    # Serialize checks with edits, including simultaneous manual and timer runs.
    count = 0
    with transaction() as db:
        for event, lead in pending(db):
            subject = " ".join(f"Follow up with {lead.lead_name} ({lead.lead_id})".split())
            body = (f"Owner: {lead.owner}\n{lead.reason}. Due {t.format_ist(lead.due_at)}."
                    "\nContact the lead and log the outcome in the tracker.")
            if SMTP:
                try:
                    send(subject, body)
                except (OSError, ValueError, KeyError, smtplib.SMTPException):
                    return count, "SMTP failed. Check the test inbox and server settings. Retry in 30 seconds."
            db.execute("INSERT INTO mail VALUES(?,?,?,?,?)",
                       (event, subject, body, now().isoformat(), CHANNEL))
            count += 1
    return count, ""


def worker(stop):
    while not stop.is_set():
        try:
            _, api.state.error = scan()
        except Exception:
            logging.exception("Reminder scan failed")
            api.state.error = "Reminder check failed. Check server logs."
        stop.wait(30)


@asynccontextmanager
async def lifespan(app):
    initialize()
    app.state.error = ""
    stop = threading.Event()
    thread = threading.Thread(target=worker, args=(stop,), daemon=True)
    thread.start()
    yield
    stop.set()
    thread.join(timeout=10)


api = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None)
api.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1", "testserver"])
api.mount("/assets", StaticFiles(directory=ROOT / "web"), name="assets")


@api.middleware("http")
async def guard(request: Request, call_next):
    if request.method != "GET" and request.headers.get("X-Tracker") != "1":
        return Response(status_code=403)
    response = await call_next(request)
    response.headers["Cache-Control"] = "no-store"
    response.headers["X-Frame-Options"] = "DENY"
    return response


@api.get("/")
def home():
    return FileResponse(ROOT / "web/landing.html")


@api.get("/workspace")
def workspace():
    return FileResponse(ROOT / "web/index.html")


@api.get("/state")
def state():
    with transaction() as db:
        return dict(sheet=bool(os.getenv("LEADS_SHEET_ID")), leads=analyze(db), hours=window(db), channel=CHANNEL,
                    error=api.state.error, messages=[dict(r) for r in db.execute(
                        "SELECT * FROM mail ORDER BY sent DESC LIMIT 200")])


class Entry(BaseModel):
    name: str = Field(max_length=100)
    owner: str = Field(max_length=60)
    age: int = Field(ge=0, le=87600)


@api.post("/leads")
def add(item: Entry):
    if not item.name.strip():
        raise HTTPException(422, "Enter a lead name.")
    with transaction() as db:
        created = now() - timedelta(hours=item.age)
        key = "L-" + uuid.uuid4().hex[:8].upper()
        db.execute("INSERT INTO leads VALUES(?,?,?,?,?,?)",
                   (key, item.name.strip(), item.owner.strip() or "Unassigned",
                    "New", created.isoformat(), ""))
        return {"id": key}


class Edit(BaseModel):
    id: str
    action: str
    owner: str = Field(max_length=60)
    version: str


@api.post("/update")
def update(item: Edit):
    with transaction() as db:
        row = db.execute("SELECT * FROM leads WHERE lead_id=?", (item.id,)).fetchone()
        if not row:
            raise HTTPException(404, "Lead missing")
        status, last = row["status"], row["last_contacted_at"]
        if item.version != "|".join([status, last, row["owner"]]):
            raise HTTPException(409, "This lead changed. Refresh before editing.")
        if item.action == "Contacted" and status in ("New", "Contacted"):
            status, last = "Contacted", now().isoformat()
        elif item.action in ("Won", "Lost", "Keep"):
            if item.action != "Keep":
                status = item.action
        elif item.action == "Reopen" and status in ("Won", "Lost"):
            status = "Contacted" if last else "New"
        else:
            raise HTTPException(422, "Invalid action")
        db.execute("UPDATE leads SET owner=?,status=?,last_contacted_at=? WHERE lead_id=?",
                   (item.owner.strip() or "Unassigned", status, last, item.id))


@api.post("/settings")
def settings(hours: int):
    if not 1 <= hours <= 720:
        raise HTTPException(422, "Choose 1–720 hours.")
    with transaction() as db:
        db.execute("UPDATE settings SET hours=?", (hours,))


def import_rows(data):
    rows, error = t.read_csv(data)
    if error or not 1 <= len(rows) <= 1000:
        raise HTTPException(422, error or "Import between 1 and 1,000 rows.")
    result = t.analyze_leads(rows, now=now())
    if result.issues:
        raise HTTPException(422, " ".join(f"Row {i.row}: {i.message}" for i in result.issues[:4]))
    with transaction() as db:
        ids = {r[0] for r in db.execute("SELECT lead_id FROM leads")}
        added = 0
        for lead in result.leads:
            if lead.lead_id not in ids:
                insert(db, lead)
                added += 1
        return {"added": added, "skipped": len(rows)-added}


@api.post("/import")
async def upload(request: Request):
    data = bytearray()
    async for chunk in request.stream():
        data.extend(chunk)
        if len(data) > 1000000:
            raise HTTPException(413, "CSV exceeds 1 MB.")
    return import_rows(bytes(data))


@api.post("/sheet")
def sheet():
    try:
        data = sheets.fetch_csv()
    except Exception:
        raise HTTPException(502, "Cannot read Leads. Check Sheets access, credentials and the 1,000-row limit.") from None
    return import_rows(data)


@api.post("/scan")
def check():
    count, api.state.error = scan()
    return {"count": count, "error": api.state.error}


@api.get("/report")
def report(owner: str = ""):
    with transaction() as db:
        leads = [l for l in analyze(db) if not owner or l.owner == owner]
        return Response(t.overdue_report_csv(leads), media_type="text/csv",
                        headers={"Content-Disposition": "attachment; filename=overdue.csv"})


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(api, host="127.0.0.1", port=8000)
