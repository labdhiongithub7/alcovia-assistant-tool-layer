"""The read tools against the real data, including the parts of it that are wrong."""

from tests.support import ServiceTestCase


class ListStudentsTest(ServiceTestCase):
    def test_name_filter_ignores_case_and_matches_part_of_a_name(self):
        data = self.ok("list_students", "P004", "parent", name="anaya")
        self.assertEqual([s["student_id"] for s in data["students"]], ["ST006"])

        data = self.ok("list_students", "P004", "parent", name="SETHI")
        self.assertEqual([s["student_id"] for s in data["students"]], ["ST005", "ST006"])

    def test_name_that_matches_nobody_is_an_empty_list_not_an_error(self):
        data = self.ok("list_students", "P001", "parent", name="Zoya")
        self.assertEqual(data["students"], [])

    def test_a_name_stored_with_extra_spacing_is_served_trimmed(self):
        data = self.ok("list_students", "P011", "parent")
        name = data["students"][0]["name"]
        self.assertEqual(name, name.strip())
        self.assertEqual(name, " ".join(name.split()))
        # And the filter still finds it.
        data = self.ok("list_students", "P011", "parent", name="Aarav Khanna")
        self.assertEqual([s["student_id"] for s in data["students"]], ["ST011"])

    def test_teen_sees_only_themselves(self):
        data = self.ok("list_students", "ST008", "teen")
        self.assertEqual([s["student_id"] for s in data["students"]], ["ST008"])


class RoadmapTest(ServiceTestCase):
    def test_roadmap_keeps_goal_and_milestone_order(self):
        data = self.ok("get_roadmap", "ST001", "teen", student_id="ST001")
        self.assertEqual([g["goal_id"] for g in data["goals"]], ["ST001-G1", "ST001-G2"])
        self.assertEqual(
            [m["milestone_id"] for m in data["goals"][0]["milestones"]],
            ["ST001-G1-M1", "ST001-G1-M2", "ST001-G1-M3", "ST001-G1-M4"],
        )
        self.assertEqual(data["updated_at"], "2026-12-01")

    def test_roadmap_needs_a_student_id(self):
        self.refused("get_roadmap", "P001", "parent", expect="invalid_request")


class SessionBucketingTest(ServiceTestCase):
    def test_upcoming_comes_from_the_clock_not_the_status_field(self):
        # S006 for ST002 started on 15 December but still says "scheduled",
        # because the sheet behind it was never updated. Now is 21 December.
        upcoming = self.ok("list_sessions", "P002", "parent", student_id="ST002", status="upcoming")
        self.assertNotIn("S006", [s["session_id"] for s in upcoming["sessions"]])

        past = self.ok("list_sessions", "P002", "parent", student_id="ST002", status="past")
        by_id = {s["session_id"]: s for s in past["sessions"]}
        self.assertIn("S006", by_id)
        self.assertEqual(by_id["S006"]["status"], "scheduled")  # served as stored, not corrected

    def test_a_utc_timestamp_is_compared_as_the_same_moment(self):
        # S007 is 2026-12-21T06:00:00Z, which is 11:30 IST, after the 10:00
        # "now". Read as a bare wall clock it would look like the past.
        upcoming = self.ok("list_sessions", "P008", "parent", student_id="ST007", status="upcoming")
        self.assertIn("S007", [s["session_id"] for s in upcoming["sessions"]])

        # S008 is 2026-12-20T12:30:00Z, which is 18:00 IST on the 20th: past.
        past = self.ok("list_sessions", "P010", "parent", student_id="ST010", status="past")
        self.assertIn("S008", [s["session_id"] for s in past["sessions"]])

    def test_cancelled_sessions_are_not_offered_as_upcoming(self):
        # S009 for ST004 is in the future but was cancelled by the parent.
        upcoming = self.ok("list_sessions", "P005", "parent", student_id="ST004", status="upcoming")
        self.assertNotIn("S009", [s["session_id"] for s in upcoming["sessions"]])

        everything = self.ok("list_sessions", "P005", "parent", student_id="ST004")
        by_id = {s["session_id"]: s for s in everything["sessions"]}
        self.assertEqual(by_id["S009"]["status"], "cancelled")

    def test_a_duplicated_session_is_only_served_once(self):
        everything = self.ok("list_sessions", "P012", "parent", student_id="ST012")
        ids = [s["session_id"] for s in everything["sessions"]]
        self.assertEqual(ids.count("S057"), 1)
        self.assertEqual(len(ids), len(set(ids)))

    def test_sessions_are_earliest_first(self):
        everything = self.ok("list_sessions", "P001", "parent", student_id="ST001")
        ids = [s["session_id"] for s in everything["sessions"]]
        self.assertEqual(ids, ["S015", "S014", "S013", "S001", "S016"])

    def test_summary_is_null_when_nothing_was_shared_with_the_family(self):
        everything = self.ok("list_sessions", "P001", "parent", student_id="ST001")
        by_id = {s["session_id"]: s for s in everything["sessions"]}
        self.assertIsNone(by_id["S001"]["summary"])  # stored as an empty string
        self.assertEqual(by_id["S013"]["summary"], "Worked on the project plan and next milestones.")

    def test_status_filter_only_accepts_the_two_words(self):
        self.refused("list_sessions", "P001", "parent", expect="invalid_request", student_id="ST001", status="future")


class ProgressTest(ServiceTestCase):
    def test_slash_dates_are_read_day_first(self):
        # L006 is stored as 17/12/2026. Month-first it would be invalid, and
        # 07/12 and 09/11 would silently land in the wrong month.
        data = self.ok("get_progress", "P002", "parent", student_id="ST002")
        by_id = {e["log_id"]: e for e in data["entries"]}
        self.assertEqual(by_id["L006"]["date"], "2026-12-17")

        data = self.ok("get_progress", "P011", "parent", student_id="ST011")
        by_id = {e["log_id"]: e for e in data["entries"]}
        self.assertEqual(by_id["L042"]["date"], "2026-11-09")

    def test_a_lower_case_student_id_in_the_log_still_belongs_to_the_student(self):
        # L010 is stored against "st003".
        data = self.ok("get_progress", "P003", "parent", student_id="ST003")
        self.assertIn("L010", [e["log_id"] for e in data["entries"]])

    def test_range_bounds_are_inclusive(self):
        data = self.ok("get_progress", "P012", "parent", student_id="ST012", **{"from": "2026-12-05", "to": "2026-12-10"})
        self.assertEqual([e["log_id"] for e in data["entries"]], ["L046", "L047"])

    def test_empty_range_is_an_empty_list(self):
        data = self.ok("get_progress", "P012", "parent", student_id="ST012", **{"from": "2026-01-01", "to": "2026-02-01"})
        self.assertEqual(data["entries"], [])

    def test_backwards_range_is_refused(self):
        self.refused(
            "get_progress", "P012", "parent", expect="invalid_request",
            student_id="ST012", **{"from": "2026-12-31", "to": "2026-01-01"},
        )

    def test_unparseable_date_is_refused(self):
        self.refused(
            "get_progress", "P012", "parent", expect="invalid_request",
            student_id="ST012", **{"from": "last tuesday"},
        )

    def test_entries_are_earliest_first(self):
        data = self.ok("get_progress", "P001", "parent", student_id="ST001")
        dates = [e["date"] for e in data["entries"]]
        self.assertEqual(dates, sorted(dates))
