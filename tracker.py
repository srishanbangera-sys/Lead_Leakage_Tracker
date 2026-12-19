"""Lead Leakage Tracker, Stage 1: CSV parsing and follow-up classification.

Standard library only and independent of Streamlit. Google Sheets rows can be
fed to analyze_leads() later as dicts keyed by the CSV column names.
"""

from __future__ import annotations

import csv
import io
import math
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Iterable, Mapping

REQUIRED_COLUMNS = (
    "lead_id",
    "lead_name",
    "owner",
    "status",
    "created_at",
    "last_contacted_at",
)
DEFAULT_FOLLOW_UP_HOURS = 48  # demo assumption, not an agreed company policy
FORMAT_ERROR_KEY = "_format_error"  # set by read_csv() on structurally broken rows

IST = timezone(timedelta(hours=5, minutes=30), "IST")
DEMO_NOW = datetime(2026, 12, 15, 4, 30, tzinfo=timezone.utc)  # 15 Dec 2026, 10:00 AM IST

OVERDUE, ON_TRACK, CLOSED = "Overdue", "On track", "Closed"
_STATUSES = {"new": "New", "contacted": "Contacted", "won": "Won", "lost": "Lost"}
_CLOSED_STATUSES = {"Won", "Lost"}
_RESULT_ORDER = {OVERDUE: 0, ON_TRACK: 1, CLOSED: 2}
_EPOCH = datetime(1970, 1, 1, tzinfo=timezone.utc)


@dataclass(frozen=True)
class Lead:
    row: int
    lead_id: str
    lead_name: str
    owner: str
    status: str
    created_at: datetime  # UTC
    last_contacted_at: datetime | None  # UTC
    due_at: datetime | None  # UTC; None for closed leads
    result: str  # Overdue / On track / Closed
    reason: str
    overdue_by: timedelta | None


@dataclass(frozen=True)
class RowIssue:
    row: int  # spreadsheet-style row number: the header is row 1
    lead_id: str
    message: str


@dataclass
class Analysis:
    leads: list[Lead] = field(default_factory=list)
    issues: list[RowIssue] = field(default_factory=list)


# --------------------------------------------------------------------- input


def read_csv(data: bytes | str) -> tuple[list[dict], str | None]:
    """Parse CSV into records. Returns (records, file_error); file_error is a message or None."""
    if isinstance(data, bytes):
        try:
            text = data.decode("utf-8-sig")
        except UnicodeDecodeError:
            return [], "The file is not valid UTF-8 text. Export it as CSV (UTF-8)."
    else:
        text = data.lstrip("\ufeff")
    try:
        rows = list(csv.reader(io.StringIO(text, newline="")))
    except csv.Error as exc:
        return [], f"Could not parse the CSV: {exc}"
    if not rows or not any(cell.strip() for cell in rows[0]):
        return [], "The file is empty or has no header row."

    header = [cell.strip().lower() for cell in rows[0]]
    missing = [c for c in REQUIRED_COLUMNS if c not in header]
    if missing:
        return [], (
            f"Missing required column(s): {', '.join(missing)}. "
            f"Expected header: {','.join(REQUIRED_COLUMNS)}"
        )
    if len(set(header)) != len(header):
        return [], "The header row contains duplicate column names."

    records: list[dict] = []
    for fields in rows[1:]:
        if len(fields) == len(header):
            records.append(dict(zip(header, fields)))
        elif not fields:
            records.append({})  # blank line: reported as an empty row
        else:
            records.append(
                {FORMAT_ERROR_KEY: f"Expected {len(header)} columns but found {len(fields)}."}
            )
    return records, None


def parse_timestamp(value: str) -> datetime:
    """Parse ISO 8601 with a UTC offset (or Z) and return it in UTC. Raises ValueError."""
    try:
        parsed = datetime.fromisoformat(value.strip())
    except ValueError:
        raise ValueError("is not a valid ISO 8601 timestamp") from None
    if parsed.utcoffset() is None:
        raise ValueError("has no timezone offset (use e.g. +05:30 or Z)")
    return parsed.astimezone(timezone.utc)


# ------------------------------------------------------------ classification


def analyze_leads(
    records: Iterable[Mapping[str, object]],
    *,
    window_hours: float = DEFAULT_FOLLOW_UP_HOURS,
    now: datetime,
) -> Analysis:
    """Validate and classify lead records.

    records: data rows in file order (row 1 is the header, so the first record is row 2).
    window_hours: elapsed hours allowed between contacts before a lead is overdue.
    now: explicit, timezone-aware clock so results are reproducible.
    Invalid rows are skipped and reported in Analysis.issues.
    """
    if now.utcoffset() is None:
        raise ValueError("now must be timezone-aware")
    if not (math.isfinite(window_hours) and window_hours > 0):
        raise ValueError("window_hours must be a positive number")
    now_utc = now.astimezone(timezone.utc)
    window = timedelta(hours=window_hours)

    checked = [
        (row, *_check_row(record, now_utc)) for row, record in enumerate(records, start=2)
    ]

    rows_by_id: dict[str, list[int]] = defaultdict(list)
    for row, lead_id, _, _ in checked:
        if lead_id:
            rows_by_id[lead_id].append(row)

    analysis = Analysis()
    for row, lead_id, parsed, errors in checked:
        if len(rows_by_id.get(lead_id, ())) > 1:
            others = ", ".join(str(r) for r in rows_by_id[lead_id] if r != row)
            errors.append(f"Duplicate lead_id {lead_id!r} also appears in row(s) {others}")
        if errors:
            analysis.issues.append(RowIssue(row, lead_id, "; ".join(errors)))
        else:
            analysis.leads.append(_build_lead(row, parsed, window, now_utc))

    analysis.leads.sort(
        key=lambda x: (_RESULT_ORDER[x.result], x.due_at is None, x.due_at or _EPOCH, x.lead_id)
    )
    return analysis


def _text(record: Mapping[str, object], key: str) -> str:
    value = record.get(key)
    return "" if value is None else str(value).strip()


def _check_row(record: Mapping[str, object], now: datetime):
    """Return (lead_id, parsed_fields, errors) for one record."""
    if record.get(FORMAT_ERROR_KEY):
        return "", None, [str(record[FORMAT_ERROR_KEY])]
    values = {column: _text(record, column) for column in REQUIRED_COLUMNS}
    lead_id = values["lead_id"]
    if not any(values.values()):
        return "", None, ["Row is empty"]

    errors: list[str] = []
    if not lead_id:
        errors.append("lead_id is empty")
    if not values["lead_name"]:
        errors.append("lead_name is empty")

    status = _STATUSES.get(values["status"].lower())
    if status is None:
        shown = f"{values['status']!r}" if values["status"] else "is empty; it"
        errors.append(f"status {shown} must be one of New, Contacted, Won, Lost")

    created = _timestamp(values, "created_at", errors, required=True)
    last = _timestamp(values, "last_contacted_at", errors, required=False)
    if created and created > now:
        errors.append("created_at is in the future")
    if last and last > now:
        errors.append("last_contacted_at is in the future")
    if created and last and last < created:
        errors.append("last_contacted_at is earlier than created_at")

    parsed = {
        "lead_id": lead_id,
        "lead_name": values["lead_name"],
        "owner": values["owner"] or "Unassigned",
        "status": status,
        "created_at": created,
        "last_contacted_at": last,
    }
    return lead_id, parsed, errors


def _timestamp(values: dict, column: str, errors: list[str], *, required: bool):
    text = values[column]
    if not text:
        if required:
            errors.append(f"{column} is empty")
        return None
    try:
        return parse_timestamp(text)
    except ValueError as exc:
        errors.append(f"{column} {text!r} {exc}")
        return None


def _build_lead(row: int, parsed: dict, window: timedelta, now: datetime) -> Lead:
    last = parsed["last_contacted_at"]
    due_at = overdue_by = None
    if parsed["status"] in _CLOSED_STATUSES:
        result, reason = CLOSED, f"Closed ({parsed['status']})"
    else:
        due_at = (last or parsed["created_at"]) + window
        if now >= due_at:
            result, overdue_by = OVERDUE, now - due_at
            reason = "Never contacted" if last is None else "No follow-up since last contact"
        else:
            result = ON_TRACK
            reason = "Recently created; not yet contacted" if last is None else "Recently contacted"
    return Lead(row=row, due_at=due_at, result=result, reason=reason, overdue_by=overdue_by, **parsed)


def summarize(leads: Iterable[Lead]) -> dict[str, int]:
    counts = Counter(lead.result for lead in leads)
    return {
        "total": sum(counts.values()),
        "overdue": counts[OVERDUE],
        "on_track": counts[ON_TRACK],
        "closed": counts[CLOSED],
    }


# ------------------------------------------------------------------- output


def format_ist(value: datetime | None, default: str = "Never") -> str:
    if value is None:
        return default
    return f"{value.astimezone(IST):%d %b %Y, %I:%M %p} IST"


def format_duration(delta: timedelta) -> str:
    minutes = max(int(delta.total_seconds() // 60), 0)
    days, rest = divmod(minutes, 1440)
    hours, mins = divmod(rest, 60)
    if days:
        return f"{days}d {hours}h"
    if hours:
        return f"{hours}h {mins}m"
    return f"{mins}m"


def _csv_safe(value: str) -> str:
    """Stop spreadsheet apps from treating text as a formula."""
    return "'" + value if value[:1] in ("=", "+", "-", "@", "\t", "\r") else value


def overdue_report_csv(leads: Iterable[Lead]) -> str:
    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerow(
        ["lead_id", "lead_name", "owner", "status", "last_contact_ist", "due_ist", "overdue_by", "reason"]
    )
    for lead in leads:
        if lead.result != OVERDUE:
            continue
        writer.writerow(
            [
                _csv_safe(lead.lead_id),
                _csv_safe(lead.lead_name),
                _csv_safe(lead.owner),
                lead.status,
                format_ist(lead.last_contacted_at),
                format_ist(lead.due_at),
                format_duration(lead.overdue_by),
                lead.reason,
            ]
        )
    return buffer.getvalue()
