# Relay · Lead Leakage Tracker

Local evaluation workspace for a sales team. Use fictional leads only. FastAPI serves the responsive dashboard and API together. SQLite stores the pipeline, reminder history and follow-up window. The original Python classifier handles validation, deadlines and CSV reports.

**[Connect a private Google Sheet and Gmail test inbox](SETUP.md)** with the interactive launcher. This is optional. No Relay account is required.

## Start on a laptop

Use Python 3.11 or 3.12. Download this branch as a ZIP, extract it, and open a terminal in the folder containing `app.py`. Use a fresh environment. The previous Streamlit command no longer applies.

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
python app.py
```

On Windows use `py -3.12 -m venv .venv` and `.venv\Scripts\activate.bat` in Command Prompt for the first two lines. Open [Relay](http://127.0.0.1:8000) on the same laptop. Choose **Open tracker** or visit [the workspace](http://127.0.0.1:8000/workspace) directly. Leave the terminal running. Ctrl+C stops checks. No account, Node build or external mail service is needed for the local demo.

## Two-minute acceptance check

1. A fresh database shows ten sample businesses. Five are overdue, three are on track and two are closed. Initial dates shift relative to the first launch. The clock runs normally afterwards.
2. Select **Overdue**, then filter by Asha. Two leads should appear. **Add lead** with a fictional name, owner Asha and 144 hours since enquiry. The new entry should appear first.
3. Open **Reports**. Compare first-contact misses with missed repeat contacts. The bar shows overdue divided by open leads for each owner. Export all overdue rows or one owner's CSV.
4. Open **Reminders**. Allow up to 45 seconds for a 30-second check and a 15-second refresh. **Check now** runs the same scan immediately. The local test inbox should show one message for the new deadline. Repeating a check should create zero additional messages.
5. Search **Leads** for that business. Choose **Review → Log contact now → Save changes**. It returns to On track. Marking Won or Lost stops reminders. Reopening restores the original contact clock. Earlier reminder history remains visible.
6. Choose **Import leads** and select `sheet_sample.csv`. This is a snapshot of a separate fictional Google Sheet. Ten businesses should be added. Importing it twice skips existing IDs.

## Configure a new sample workspace

Set `TRACKER_DB` to a new writable path before startup for a separate database. Keep the previous file for rollback. To change the initial sample, replace `sample_leads.csv` **before** first launch with fixture dates relative to the reference clock in `tracker.py`. For actual calendar timestamps, use Import leads. Set the window in the footer from 1 to 720 elapsed hours. The default of 48 is configurable. A lead becomes overdue at the deadline, measured from last contact or creation. A new deadline creates a new reminder opportunity. Times display in India Standard Time.

### Google Sheets

Use a tab called `Leads` with these headers in columns A–F. Format timestamp cells as plain text.

```csv
lead_id,lead_name,owner,status,created_at,last_contacted_at
TEST-01,North Pier Studio,Sam,New,2026-12-15T10:00:00+05:30,
```

Use unique IDs, New / Contacted / Won / Lost and ISO timestamps with a timezone. Empty owners become Unassigned. The first invalid rows are reported and the whole batch is rejected. Limit imports to 1,000 rows and CSV uploads to 1 MB.

- For a credential-free import use File → Download → CSV and select the file in **Import leads**.
- For direct read-only intake, install `python -m pip install -r requirements-sheets.txt`. Enable the Google Sheets API for your project. Give a dedicated service account viewer access only to the sample spreadsheet. Keep credentials outside this repository. Set `GOOGLE_APPLICATION_CREDENTIALS` to that file's absolute path and `LEADS_SHEET_ID` to the ID between /d/ and /edit. Restart, select **Import leads → Import from Google Sheets**. Only new IDs are imported on demand. Update existing records in Relay. No writeback or continuous sync occurs.

### Reminders

Default delivery goes to a local SQLite inbox, visible under Reminders. No email leaves the laptop. For optional external testing, configure a test-only STARTTLS SMTP server via environment variables before launch. Set `SMTP_HOST`, `SMTP_PORT` (default 587), `SMTP_FROM`, `TEST_INBOX` and, if needed, `SMTP_USER` and `SMTP_PASSWORD`. Never commit credentials. Enabling SMTP submits all overdue fixtures to that one test address at startup. No lead or owner field controls the recipient.

The server checks while running and catches up on restart. History shows successful local deliveries or SMTP acceptance, limited to the latest 200 messages. Failed sends retry on later checks. An interrupted SMTP connection after acceptance may cause repeat delivery. Run one local server. Do not expose this unauthenticated evaluation build on a public network or use real customer data.

## Verification and recording

```sh
python -m pip install -r requirements-test.txt
python -m unittest
python -m playwright install chromium
python walkthrough.py
```

The walkthrough uses a disposable database on port 8063 with SMTP disabled. It checks phone-width overflow, desktop counts, filtering, adding and updating leads, reminder history, CSV download and import. It records the browser for approximately two minutes in `demo/Relay.webm` and saves screenshots in `demo/`. The GitHub Actions job also attempts these checks on pushes to the review branch. A recording exists only after a successful run.
