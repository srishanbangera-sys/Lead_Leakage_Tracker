"""Lead Leakage Tracker, Stage 1: read-only Streamlit dashboard (synthetic data only)."""

from datetime import datetime, timezone
from pathlib import Path

import streamlit as st

import tracker

SAMPLE_PATH = Path(__file__).resolve().parent / "sample_leads.csv"
ALL_OWNERS = "All owners"
RESULT_OPTIONS = [tracker.OVERDUE, tracker.ON_TRACK, tracker.CLOSED, "All"]


def table_rows(leads):
    return [
        {
            "Lead": f"{lead.lead_name} ({lead.lead_id})",
            "Owner": lead.owner,
            "Status": lead.status,
            "Result": lead.result,
            "Last contact": tracker.format_ist(lead.last_contacted_at),
            "Due": tracker.format_ist(lead.due_at, default="—"),
            "Overdue by": tracker.format_duration(lead.overdue_by) if lead.overdue_by is not None else "—",
            "Reason": lead.reason,
        }
        for lead in leads
    ]


st.set_page_config(page_title="Lead Leakage Tracker", layout="wide")
st.title("Lead Leakage Tracker")
st.caption("Auraa Media · Stage 1 · synthetic demo data · read-only: this app never sends messages")

uploaded = st.file_uploader("Or upload your own leads CSV", type=["csv"])
if uploaded is None:
    try:
        data = SAMPLE_PATH.read_bytes()
    except OSError as exc:
        st.error(f"Could not read the bundled sample ({SAMPLE_PATH.name}): {exc}")
        st.stop()
    now = tracker.DEMO_NOW
    st.info(
        f"Showing the bundled sample at a fixed demo clock: {tracker.format_ist(now)}. "
        "Upload a CSV to evaluate it against the current time instead."
    )
else:
    data = uploaded.getvalue()
    now = datetime.now(timezone.utc)
    st.info(f"Evaluating {uploaded.name} at the current time: {tracker.format_ist(now)}.")

with st.sidebar:
    st.header("Filters")
    window_hours = st.number_input(
        "Follow-up window (elapsed hours)",
        min_value=1,
        max_value=720,
        value=tracker.DEFAULT_FOLLOW_UP_HOURS,
        step=1,
        help="Demo assumption of 48 elapsed hours, not business hours or an agreed company policy.",
    )

records, file_error = tracker.read_csv(data)
if file_error:
    st.error(f"Cannot use this file: {file_error}")
    st.stop()

analysis = tracker.analyze_leads(records, window_hours=window_hours, now=now)

if analysis.issues:
    st.warning(
        f"{len(analysis.issues)} row(s) were skipped because of data problems. "
        "Fix them in the CSV and upload it again. Row 1 is the header."
    )
    with st.expander("Skipped rows", expanded=True):
        st.dataframe(
            [{"Row": i.row, "Lead ID": i.lead_id or "—", "Problem": i.message} for i in analysis.issues],
            hide_index=True,
        )

if not analysis.leads:
    st.info("No valid leads to show. Check the skipped rows above or upload another CSV.")
    st.stop()

summary = tracker.summarize(analysis.leads)
columns = st.columns(4)
columns[0].metric("Total valid leads", summary["total"])
columns[1].metric("Overdue", summary["overdue"])
columns[2].metric("On track", summary["on_track"])
columns[3].metric("Closed", summary["closed"])

with st.sidebar:
    owner = st.selectbox("Owner", [ALL_OWNERS] + sorted({lead.owner for lead in analysis.leads}))
    result = st.selectbox("Result", RESULT_OPTIONS, index=0)

owner_leads = [lead for lead in analysis.leads if owner == ALL_OWNERS or lead.owner == owner]
visible = [lead for lead in owner_leads if result == "All" or lead.result == result]
overdue_leads = [lead for lead in owner_leads if lead.result == tracker.OVERDUE]

st.subheader(f"{len(visible)} lead(s) shown")
if visible:
    st.dataframe(table_rows(visible), hide_index=True)
elif summary["overdue"] == 0 and result == tracker.OVERDUE:
    st.success(f"No leads are overdue with a {window_hours}-hour follow-up window.")
else:
    st.info("No leads match these filters. Try the 'All' result or a different owner.")

st.download_button(
    "Download overdue report (CSV)",
    data=tracker.overdue_report_csv(overdue_leads),
    file_name="overdue_leads_report.csv",
    mime="text/csv",
    disabled=not overdue_leads,
    help="Overdue leads for the selected owner, whatever the Result filter says.",
)
