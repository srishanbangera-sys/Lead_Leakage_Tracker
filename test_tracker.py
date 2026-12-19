import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

import tracker

SAMPLE_PATH = Path(__file__).resolve().parent / "sample_leads.csv"
NOW = datetime(2026, 1, 15, 12, 0, tzinfo=timezone.utc)


def rec(**overrides):
    base = {
        "lead_id": "L-1",
        "lead_name": "Test Co",
        "owner": "Asha",
        "status": "New",
        "created_at": "2026-01-10T12:00:00Z",
        "last_contacted_at": "",
    }
    base.update(overrides)
    return base


def analyze(*records, window_hours=48):
    return tracker.analyze_leads(list(records), window_hours=window_hours, now=NOW)


class ClassificationTests(unittest.TestCase):
    def test_deadline_boundary_is_overdue(self):
        exactly = analyze(rec(created_at="2026-01-13T12:00:00Z")).leads[0]
        one_second_early = analyze(rec(created_at="2026-01-13T12:00:01Z")).leads[0]
        self.assertEqual(exactly.result, "Overdue")
        self.assertEqual(exactly.overdue_by, timedelta(0))
        self.assertEqual(one_second_early.result, "On track")

    def test_never_contacted_uses_created_at(self):
        lead = analyze(rec()).leads[0]
        self.assertEqual(lead.result, "Overdue")
        self.assertEqual(lead.reason, "Never contacted")
        self.assertEqual(lead.due_at, datetime(2026, 1, 12, 12, 0, tzinfo=timezone.utc))

    def test_last_contact_overrides_created_at(self):
        recent = analyze(rec(status="Contacted", last_contacted_at="2026-01-15T11:00:00Z")).leads[0]
        self.assertEqual(recent.result, "On track")
        self.assertEqual(recent.due_at, datetime(2026, 1, 17, 11, 0, tzinfo=timezone.utc))
        stale = analyze(rec(status="Contacted", last_contacted_at="2026-01-13T11:00:00Z")).leads[0]
        self.assertEqual(stale.result, "Overdue")
        self.assertEqual(stale.reason, "No follow-up since last contact")

    def test_closed_leads_are_never_overdue(self):
        result = analyze(
            rec(lead_id="W", status="  wOn "),
            rec(lead_id="L", status="LOST", created_at="2025-01-01T00:00:00Z"),
        )
        self.assertEqual({lead.result for lead in result.leads}, {"Closed"})
        self.assertTrue(all(lead.due_at is None and lead.overdue_by is None for lead in result.leads))
        self.assertEqual(tracker.summarize(result.leads)["overdue"], 0)

    def test_blank_owner_is_unassigned(self):
        self.assertEqual(analyze(rec(owner="  ")).leads[0].owner, "Unassigned")

    def test_follow_up_moves_overdue_lead_back_to_on_track(self):
        before = analyze(rec(status="New")).leads[0]
        after = analyze(rec(status="Contacted", last_contacted_at="2026-01-15T10:00:00Z")).leads[0]
        self.assertEqual(before.result, "Overdue")
        self.assertEqual(after.result, "On track")
        self.assertEqual(after.reason, "Recently contacted")

    def test_window_is_configurable(self):
        record = rec(created_at="2026-01-13T12:00:00Z")
        self.assertEqual(analyze(record, window_hours=72).leads[0].result, "On track")
        self.assertEqual(analyze(record, window_hours=24).leads[0].result, "Overdue")

    def test_overdue_sorted_most_overdue_first_then_on_track_then_closed(self):
        result = analyze(
            rec(lead_id="C", status="Won"),
            rec(lead_id="T", created_at="2026-01-15T00:00:00Z"),
            rec(lead_id="B", created_at="2026-01-12T00:00:00Z"),
            rec(lead_id="A", created_at="2026-01-10T00:00:00Z"),
        )
        self.assertEqual([lead.lead_id for lead in result.leads], ["A", "B", "T", "C"])

    def test_bad_arguments_raise(self):
        with self.assertRaises(ValueError):
            tracker.analyze_leads([rec()], window_hours=0, now=NOW)
        with self.assertRaises(ValueError):
            tracker.analyze_leads([rec()], window_hours=48, now=datetime(2026, 1, 15, 12, 0))


class ValidationTests(unittest.TestCase):
    def test_invalid_rows_are_reported_with_row_numbers_and_skipped(self):
        result = analyze(
            rec(lead_id="OK"),  # row 2
            rec(lead_id="B1", status="Pending"),  # row 3
            rec(lead_id="B2", created_at="2026-01-10 09:00"),  # row 4: no offset
            rec(lead_id="B3", created_at="not a date"),  # row 5
            rec(lead_id="B4", created_at="2026-01-16T00:00:00Z"),  # row 6: future
            rec(lead_id="B5", status="Contacted", last_contacted_at="2026-01-09T00:00:00Z"),  # row 7
            rec(lead_id=" "),  # row 8: empty id
            rec(lead_id="B7", last_contacted_at="2026-02-01T00:00:00Z"),  # row 9: future contact
            rec(lead_id="B8", created_at=""),  # row 10
            rec(lead_id="B9", lead_name=""),  # row 11
        )
        self.assertEqual([lead.lead_id for lead in result.leads], ["OK"])
        self.assertEqual([issue.row for issue in result.issues], list(range(3, 12)))
        messages = {issue.row: issue.message for issue in result.issues}
        self.assertIn("status 'Pending'", messages[3])
        self.assertIn("no timezone offset", messages[4])
        self.assertIn("not a valid ISO 8601", messages[5])
        self.assertIn("created_at is in the future", messages[6])
        self.assertIn("earlier than created_at", messages[7])
        self.assertIn("lead_id is empty", messages[8])
        self.assertIn("last_contacted_at is in the future", messages[9])
        self.assertIn("created_at is empty", messages[10])
        self.assertIn("lead_name is empty", messages[11])

    def test_timestamp_equal_to_now_is_not_future(self):
        self.assertEqual(len(analyze(rec(created_at="2026-01-15T12:00:00Z")).leads), 1)

    def test_duplicate_ids_skip_every_copy_and_name_the_other_rows(self):
        result = analyze(rec(lead_id="D"), rec(lead_id="X"), rec(lead_id="D", lead_name="Other"))
        self.assertEqual([lead.lead_id for lead in result.leads], ["X"])
        self.assertEqual([issue.row for issue in result.issues], [2, 4])
        self.assertIn("row(s) 4", result.issues[0].message)
        self.assertIn("row(s) 2", result.issues[1].message)

    def test_empty_row_and_wrong_column_count(self):
        records, error = tracker.read_csv(
            "lead_id,lead_name,owner,status,created_at,last_contacted_at\n"
            "A,Acme,Asha,New,2026-01-10T12:00:00Z,\n"
            "\n"
            "B,Broken,Asha,New\n"
        )
        self.assertIsNone(error)
        result = analyze(*records)
        self.assertEqual([lead.lead_id for lead in result.leads], ["A"])
        self.assertEqual([(i.row, i.message) for i in result.issues],
                         [(3, "Row is empty"), (4, "Expected 6 columns but found 4.")])


class FileLevelTests(unittest.TestCase):
    def test_missing_headers_give_file_error(self):
        records, error = tracker.read_csv("lead_id,lead_name\nA,Acme\n")
        self.assertEqual(records, [])
        self.assertIn("owner", error)
        self.assertIn("last_contacted_at", error)

    def test_empty_file_and_bad_encoding(self):
        self.assertIsNotNone(tracker.read_csv("")[1])
        self.assertIn("UTF-8", tracker.read_csv(b"\xff\xfe\x00bad")[1])

    def test_bom_and_header_case_are_tolerated(self):
        data = "\ufeffLead_ID,lead_name,owner,status,created_at,last_contacted_at\r\nA,Acme,,New,2026-01-10T12:00:00Z,\r\n"
        records, error = tracker.read_csv(data.encode("utf-8"))
        self.assertIsNone(error)
        self.assertEqual(analyze(*records).leads[0].owner, "Unassigned")


class TimezoneTests(unittest.TestCase):
    def test_offsets_and_z_are_normalised_to_utc(self):
        self.assertEqual(
            tracker.parse_timestamp("2026-01-10T17:30:00+05:30"),
            tracker.parse_timestamp("2026-01-10T12:00:00Z"),
        )
        self.assertEqual(tracker.parse_timestamp("2026-01-10T12:00:00Z").utcoffset(), timedelta(0))

    def test_display_is_in_ist(self):
        self.assertEqual(tracker.format_ist(NOW), "15 Jan 2026, 05:30 PM IST")
        self.assertEqual(tracker.format_ist(None), "Never")
        lead = analyze(rec(created_at="2026-01-13T17:30:00+05:30")).leads[0]
        self.assertEqual(lead.due_at, datetime(2026, 1, 15, 12, 0, tzinfo=timezone.utc))
        self.assertEqual(tracker.format_ist(lead.due_at), "15 Jan 2026, 05:30 PM IST")

    def test_format_duration(self):
        self.assertEqual(tracker.format_duration(timedelta(0)), "0m")
        self.assertEqual(tracker.format_duration(timedelta(hours=1, minutes=30)), "1h 30m")
        self.assertEqual(tracker.format_duration(timedelta(days=3, hours=1)), "3d 1h")


class SampleDataTests(unittest.TestCase):
    def setUp(self):
        records, error = tracker.read_csv(SAMPLE_PATH.read_bytes())
        self.assertIsNone(error)
        self.records = records

    def test_default_csv_counts(self):
        result = tracker.analyze_leads(self.records, window_hours=48, now=tracker.DEMO_NOW)
        self.assertEqual(result.issues, [])
        self.assertEqual(
            tracker.summarize(result.leads), {"total": 10, "overdue": 5, "on_track": 3, "closed": 2}
        )
        overdue = [lead.lead_id for lead in result.leads if lead.result == "Overdue"]
        self.assertEqual(overdue, ["L-1001", "L-1006", "L-1003", "L-1009", "L-1005"])
        owners = {lead.lead_id: lead.owner for lead in result.leads}
        self.assertEqual(owners["L-1006"], "Unassigned")

    def test_sample_with_72_hour_window(self):
        result = tracker.analyze_leads(self.records, window_hours=72, now=tracker.DEMO_NOW)
        self.assertEqual(
            tracker.summarize(result.leads), {"total": 10, "overdue": 3, "on_track": 5, "closed": 2}
        )

    def test_overdue_report_csv(self):
        result = tracker.analyze_leads(self.records, window_hours=48, now=tracker.DEMO_NOW)
        lines = tracker.overdue_report_csv(result.leads).splitlines()
        self.assertEqual(len(lines), 6)  # header + 5 overdue leads
        self.assertTrue(lines[1].startswith("L-1001,Riverside Dental Clinic,Asha,New,Never,"))

    def test_report_neutralises_spreadsheet_formulas(self):
        result = analyze(rec(lead_name="=HYPERLINK(\"http://x\")"))
        self.assertIn("'=HYPERLINK", tracker.overdue_report_csv(result.leads))


if __name__ == "__main__":
    unittest.main()
