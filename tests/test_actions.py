"""The three action tools. Every one of these changes a family's week, so the
tests are mostly about what has to be refused and what has to be visible
afterwards."""

import json

from tests.support import ServiceTestCase


class RescheduleTest(ServiceTestCase):
    def test_moving_a_session_shows_up_in_the_next_read(self):
        self.ok("reschedule_session", "P014", "parent", session_id="S005", new_datetime="2026-12-28T17:30:00+05:30")
        upcoming = self.ok("list_sessions", "P014", "parent", student_id="ST014", status="upcoming")
        by_id = {s["session_id"]: s for s in upcoming["sessions"]}
        self.assertEqual(by_id["S005"]["start"], "2026-12-28T17:30:00+05:30")

    def test_nothing_else_about_the_session_changes(self):
        before = self.ok("list_sessions", "P014", "parent", student_id="ST014")
        before = {s["session_id"]: s for s in before["sessions"]}["S005"]

        after = self.ok("reschedule_session", "P014", "parent", session_id="S005", new_datetime="2026-12-28T17:30:00+05:30")
        after = after["session"]

        self.assertEqual(after["student_id"], before["student_id"])
        self.assertEqual(after["mentor_name"], before["mentor_name"])
        self.assertEqual(after["duration_min"], before["duration_min"])
        self.assertEqual(after["status"], "scheduled")

    def test_a_time_with_no_offset_is_read_as_ist(self):
        data = self.ok("reschedule_session", "P014", "parent", session_id="S005", new_datetime="2026-12-28T17:30:00")
        self.assertEqual(data["session"]["start"], "2026-12-28T17:30:00+05:30")

    def test_a_teen_can_move_their_own_session(self):
        data = self.ok("reschedule_session", "ST001", "teen", session_id="S001", new_datetime="2026-12-23T18:00:00+05:30")
        self.assertEqual(data["session"]["start"], "2026-12-23T18:00:00+05:30")

    def test_a_coach_can_move_a_session_for_their_student(self):
        self.ok("reschedule_session", "C01", "coach", session_id="S001", new_datetime="2026-12-23T18:00:00+05:30")

    # ---------------------------------------------------------- refusals

    def test_a_session_that_has_already_happened_cannot_be_moved(self):
        error = self.refused(
            "reschedule_session", "P001", "parent", expect="invalid_request",
            session_id="S013", new_datetime="2026-12-30T17:00:00+05:30",
        )
        self.assertIn("past", error["message"])

    def test_a_cancelled_session_cannot_be_moved(self):
        error = self.refused(
            "reschedule_session", "P005", "parent", expect="invalid_request",
            session_id="S009", new_datetime="2026-12-30T17:00:00+05:30",
        )
        self.assertIn("cancelled", error["message"])

    def test_a_new_time_in_the_past_is_refused(self):
        self.refused(
            "reschedule_session", "P001", "parent", expect="invalid_request",
            session_id="S001", new_datetime="2026-12-01T18:00:00+05:30",
        )

    def test_less_than_twelve_hours_notice_is_refused_and_says_the_earliest_time(self):
        # Now is 2026-12-21T10:00 IST, so 20:00 the same day is ten hours away.
        error = self.refused(
            "reschedule_session", "P001", "parent", expect="invalid_request",
            session_id="S001", new_datetime="2026-12-21T20:00:00+05:30",
        )
        self.assertIn("12 hours", error["message"])
        self.assertIn("2026-12-21T22:00:00", error["message"])

    def test_exactly_twelve_hours_notice_is_allowed(self):
        self.ok("reschedule_session", "P001", "parent", session_id="S001", new_datetime="2026-12-21T22:00:00+05:30")

    def test_the_third_reschedule_of_the_month_is_allowed_and_the_fourth_is_not(self):
        for day in (23, 24, 25):
            self.ok(
                "reschedule_session", "P001", "parent",
                session_id="S001", new_datetime=f"2026-12-{day}T18:00:00+05:30",
            )
        error = self.refused(
            "reschedule_session", "P001", "parent", expect="invalid_request",
            session_id="S001", new_datetime="2026-12-26T18:00:00+05:30",
        )
        self.assertIn("3", error["message"])

    def test_a_double_booking_asks_instead_of_guessing(self):
        # ST001 already has S016 at 2027-01-05 17:30.
        error = self.refused(
            "reschedule_session", "P001", "parent", expect="needs_clarification",
            session_id="S001", new_datetime="2027-01-05T17:30:00+05:30",
        )
        self.assertIn("S016", error["message"])

    def test_a_back_to_back_time_is_not_a_clash(self):
        # S016 runs 17:30 to 18:15. Starting at 18:15 is tight, not overlapping.
        self.ok("reschedule_session", "P001", "parent", session_id="S001", new_datetime="2027-01-05T18:15:00+05:30")

    def test_a_bad_timestamp_is_refused_with_an_example(self):
        error = self.refused(
            "reschedule_session", "P001", "parent", expect="invalid_request",
            session_id="S001", new_datetime="next tuesday",
        )
        self.assertIn("2026-12-28T17:30:00+05:30", error["message"])

    def test_unknown_and_missing_session_ids(self):
        self.refused(
            "reschedule_session", "P001", "parent", expect="not_found",
            session_id="S999", new_datetime="2026-12-30T17:00:00+05:30",
        )
        self.refused(
            "reschedule_session", "P001", "parent", expect="invalid_request",
            new_datetime="2026-12-30T17:00:00+05:30",
        )

    def test_a_refused_reschedule_changes_nothing(self):
        self.refused(
            "reschedule_session", "P005", "parent", expect="invalid_request",
            session_id="S009", new_datetime="2026-12-30T17:00:00+05:30",
        )
        everything = self.ok("list_sessions", "P005", "parent", student_id="ST004")
        by_id = {s["session_id"]: s for s in everything["sessions"]}
        self.assertEqual(by_id["S009"]["start"], "2026-12-23T18:00:00+05:30")


class ActionLogTest(ServiceTestCase):
    def test_a_successful_action_is_written_to_the_log(self):
        self.ok("reschedule_session", "P014", "parent", session_id="S005", new_datetime="2026-12-28T17:30:00+05:30")
        lines = self.action_lines()
        self.assertEqual(len(lines), 1)
        entry = lines[0]
        self.assertEqual(entry["tool"], "reschedule_session")
        self.assertEqual(entry["caller_id"], "P014")
        self.assertEqual(entry["role"], "parent")
        self.assertEqual(entry["args"]["session_id"], "S005")
        self.assertEqual(entry["result"]["previous_start"], "2026-12-29T16:30:00+05:30")
        self.assertEqual(entry["result"]["session"]["start"], "2026-12-28T17:30:00+05:30")
        self.assertTrue(entry["at"])

    def test_the_log_is_one_line_per_action_and_appends(self):
        self.ok("log_feedback", "ST010", "teen", student_id="ST010", text="One.")
        self.ok("log_feedback", "ST010", "teen", student_id="ST010", text="Two.")
        self.assertEqual([line["tool"] for line in self.action_lines()], ["log_feedback", "log_feedback"])


class EscalateTest(ServiceTestCase):
    def test_it_goes_to_the_students_own_coach(self):
        data = self.ok(
            "escalate_to_coach", "P009", "parent",
            student_id="ST009", reason="mentor_change", summary="Timings clash with football practice.",
        )
        self.assertEqual(data["task"]["coach_id"], "C02")  # ST009's coach
        self.assertEqual(data["task"]["student_id"], "ST009")
        self.assertEqual(data["task"]["reason"], "mentor_change")

    def test_task_ids_are_unique(self):
        first = self.ok("escalate_to_coach", "P001", "parent", student_id="ST001", reason="other", summary="A.")["task"]
        second = self.ok("escalate_to_coach", "P001", "parent", student_id="ST001", reason="other", summary="B.")["task"]
        self.assertNotEqual(first["task_id"], second["task_id"])

    def test_reason_and_summary_are_required(self):
        self.refused("escalate_to_coach", "P001", "parent", expect="invalid_request", student_id="ST001", summary="A.")
        self.refused("escalate_to_coach", "P001", "parent", expect="invalid_request", student_id="ST001", reason="other")
        self.refused(
            "escalate_to_coach", "P001", "parent", expect="invalid_request",
            student_id="ST001", reason="  ", summary="A.",
        )

    def test_a_coach_can_escalate_to_themselves_for_their_own_student(self):
        data = self.ok("escalate_to_coach", "C01", "coach", student_id="ST001", reason="wellbeing", summary="Note.")
        self.assertEqual(data["task"]["coach_id"], "C01")


class FeedbackTest(ServiceTestCase):
    def test_it_records_against_the_right_student(self):
        data = self.ok("log_feedback", "ST010", "teen", student_id="ST010", text="The workshop was too fast.")
        self.assertEqual(data["feedback"]["student_id"], "ST010")
        self.assertTrue(data["feedback"]["feedback_id"])

    def test_ids_are_unique(self):
        first = self.ok("log_feedback", "ST010", "teen", student_id="ST010", text="A.")["feedback"]
        second = self.ok("log_feedback", "ST010", "teen", student_id="ST010", text="B.")["feedback"]
        self.assertNotEqual(first["feedback_id"], second["feedback_id"])

    def test_empty_text_is_refused(self):
        self.refused("log_feedback", "ST010", "teen", expect="invalid_request", student_id="ST010", text="")
        self.refused("log_feedback", "ST010", "teen", expect="invalid_request", student_id="ST010", text="   ")

    def test_a_parent_can_log_feedback_for_their_child(self):
        self.ok("log_feedback", "P001", "parent", student_id="ST001", text="We would like more homework.")
