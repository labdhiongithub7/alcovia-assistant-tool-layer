"""The data layer on its own: the formats it accepts and the mess it removes."""

import unittest

from app.data import Dataset, match_key, parse_date, parse_datetime, tidy
from app.errors import ToolError
from tests.paths import SOURCE_DATA, read_source


class DateParsingTest(unittest.TestCase):
    def test_iso_dates(self):
        self.assertEqual(parse_date("2026-11-06").isoformat(), "2026-11-06")

    def test_slash_dates_are_day_first(self):
        self.assertEqual(parse_date("17/12/2026").isoformat(), "2026-12-17")
        self.assertEqual(parse_date("07/12/2026").isoformat(), "2026-12-07")

    def test_a_date_that_is_not_a_date_is_refused(self):
        for value in ("last tuesday", "2026-13-01", "", None, 42):
            with self.subTest(value=value):
                with self.assertRaises(ToolError) as caught:
                    parse_date(value)
                self.assertEqual(caught.exception.code, "invalid_request")

    def test_zulu_is_the_same_moment_as_utc(self):
        self.assertEqual(
            parse_datetime("2026-12-21T06:00:00Z"),
            parse_datetime("2026-12-21T06:00:00+00:00"),
        )

    def test_a_time_with_no_offset_is_ist(self):
        self.assertEqual(parse_datetime("2026-12-21T10:00:00").utcoffset().total_seconds(), 19800)

    def test_bad_timestamps_are_refused(self):
        for value in ("", "tomorrow", "2026-12-21T25:00:00+05:30", None):
            with self.subTest(value=value):
                with self.assertRaises(ToolError):
                    parse_datetime(value)


class NormalisationTest(unittest.TestCase):
    def test_names_are_trimmed_and_inner_spacing_collapsed(self):
        self.assertEqual(tidy("  aarav   khanna "), "aarav khanna")
        self.assertEqual(tidy(None), "")

    def test_matching_ignores_case_and_spacing(self):
        self.assertEqual(match_key("  Aarav  Khanna "), match_key("aarav khanna"))


class DatasetTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import tempfile

        cls.tmp = tempfile.mkdtemp(prefix="alcovia-data-")
        cls.dataset = Dataset(SOURCE_DATA, f"{cls.tmp}/actions.jsonl")

    def test_now_comes_from_meta_not_the_clock(self):
        self.assertEqual(self.dataset.now.isoformat(), "2026-12-21T10:00:00+05:30")

    def test_a_duplicated_session_id_is_kept_once(self):
        source_ids = [s["session_id"] for s in read_source("sessions.json")]
        self.assertNotEqual(len(source_ids), len(set(source_ids)), "the fixture should contain a duplicate")
        self.assertEqual(len(self.dataset.sessions), len(set(source_ids)))
        self.assertEqual(self.dataset.duplicate_session_ids, ["S057"])

    def test_a_lower_case_student_id_is_folded(self):
        self.assertEqual(len([p for p in self.dataset.progress if p["student_id"] == "ST003"]), 4)
        self.assertEqual([p for p in self.dataset.progress if p["student_id"] == "st003"], [])

    def test_a_name_with_extra_spacing_is_stored_trimmed(self):
        self.assertEqual(self.dataset.students["ST011"]["name"], "aarav khanna")

    def test_staff_notes_are_not_carried_into_the_records_at_all(self):
        for session in self.dataset.sessions.values():
            self.assertNotIn("internal_note", session)
        source_notes = [s.get("internal_note") for s in read_source("sessions.json") if s.get("internal_note")]
        self.assertTrue(source_notes, "the fixture should contain staff notes")
        served = repr(list(self.dataset.sessions.values()))
        for note in source_notes:
            self.assertNotIn(note, served)

    def test_sessions_are_returned_earliest_first(self):
        starts = [s["start"] for s in self.dataset.sessions_for("ST001")]
        self.assertEqual(starts, sorted(starts))

    def test_the_cleaning_is_reported_rather_than_silent(self):
        joined = " ".join(self.dataset.warnings)
        self.assertIn("ST011", joined)
        self.assertIn("S057", joined)

    def test_a_clash_is_found_and_a_back_to_back_time_is_not(self):
        # ST001's S016 runs 2027-01-05 17:30 for 45 minutes.
        clash = self.dataset.clashing_session("ST001", parse_datetime("2027-01-05T17:45:00+05:30"), 45)
        self.assertIsNotNone(clash)
        self.assertEqual(clash["session_id"], "S016")

        none = self.dataset.clashing_session("ST001", parse_datetime("2027-01-05T18:15:00+05:30"), 45)
        self.assertIsNone(none)

    def test_a_cancelled_session_does_not_clash(self):
        # S009 is cancelled but still occupies 2026-12-23 18:00 on paper.
        self.assertIsNone(self.dataset.clashing_session("ST004", parse_datetime("2026-12-23T18:00:00+05:30"), 45))
