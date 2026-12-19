# Connect your sample Google Sheet and Gmail

Relay opens without a login. These optional steps connect your private Google services only for the current run. Use fictional records. Keep the OAuth file and app password on your own computer, outside Git, chat and recordings.

## 1. Prepare the laptop

Stop the previous server with Ctrl+C. From the project directory on Ubuntu, run the following commands. Skip the first line if you already have the virtual environment.

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-sheets.txt
```

## 2. Give Relay read access to Sheets

1. Open [Google Cloud Console](https://console.cloud.google.com/). Create or select a project. Open the [Google Sheets API](https://console.cloud.google.com/apis/library/sheets.googleapis.com) and click **Enable**.
2. Open [Google Auth Platform](https://console.cloud.google.com/auth/overview). If prompted, choose **Get started**. Enter Relay as the app name and your own Gmail for support and developer contact. For personal Gmail choose **External**. Keep the project in testing.
3. In **Audience → Test users**, add the Gmail account that can open the sample spreadsheet. Under **Data Access**, add the read-only Sheets scope `https://www.googleapis.com/auth/spreadsheets.readonly`. This grants read access to spreadsheets available to that account. Relay requests only the link you enter. For tighter isolation, use a dedicated Google account with access only to the sample.
4. Open [Clients](https://console.cloud.google.com/auth/clients). Choose **Create client → Desktop app**, give it a name and download the client JSON. Keep it in a private local folder, for example `~/Downloads/relay-client.json`. Do not upload it to GitHub.
5. Open the private **Lead Leakage Tracker — Sample Leads** spreadsheet. Check that the tab is named **Leads** and copy its address. You do not need to publish it or turn on link sharing.

See [Google's Python Sheets quickstart](https://developers.google.com/workspace/sheets/api/quickstart/python) for the console walkthrough.

## 3. Prepare Gmail self-delivery

Enable [2-Step Verification](https://myaccount.google.com/security) on the personal Gmail account. Open [App passwords](https://myaccount.google.com/apppasswords), name the app Relay, then create a dedicated app password. Enter it only at the hidden terminal prompt. Never use the normal Google password. If this option is unavailable, see [Google's eligibility notes](https://support.google.com/accounts/answer/185833) or skip Gmail and use the local inbox.

## 4. Start Relay

```bash
python connect.py
```

- Enter the full path to the Desktop JSON and paste the Sheet URL when prompted. Approve the read-only request in the browser for your own Google Cloud client. The terminal should report ten valid rows for the unchanged sample. No lead has been imported yet.
- Enter your Gmail address and the app password when prompted. The password will not appear while typing. Relay checks authentication using STARTTLS on smtp.gmail.com port 587. The sender and recipient are the same address.
- Answer **y** to send one connection check to yourself. Check Gmail. At the separate automatic reminders prompt review the number of pending messages. Answer **N** to avoid sending existing sample reminders or **y** to enable all pending and future overdue reminders for this session. Automatic delivery may send multiple individual emails after a batch import. Changing deadlines may create additional reminders.
- Open [Relay](http://127.0.0.1:8000), choose **Open tracker → Import leads → Import from Google Sheets**. Each import adds new IDs only. Existing records stay unchanged. No edits are written back to Google.
- Review **Reminders**. A local inbox entry is different from an SMTP submission. For an external test, confirm the message actually appears in your Gmail. SMTP acceptance alone does not guarantee inbox delivery.

Press Enter at either initial connection prompt to skip that service. If Sheets fails, check the API, account, test user, tab name and column format. If email fails, verify the Gmail address and create a fresh app password. Restart the launcher to try again.

Ctrl+C stops the service. Relay keeps the lead records and reminder history in SQLite. The launcher keeps Google credentials in process memory for this run only. Revoke the app password and Google access after evaluation if no longer needed. Use `python app.py` without integration environment variables to return to local mode.

## Ubuntu shortcut

From the project folder run `bash start.sh --sheet 'YOUR_SHEET_LINK'` with the private sample spreadsheet URL. This prepares an isolated Python environment and checks Downloads for a single matching Desktop OAuth client. If there are multiple candidates or no match, enter the correct JSON path locally. After Google approval, this shortcut imports new IDs automatically. Use the optional `--gmail` argument only for your own address. Never pass a password as a command-line argument. Without the sheet option, use the interactive instructions above.
