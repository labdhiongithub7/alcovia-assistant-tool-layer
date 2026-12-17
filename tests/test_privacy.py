"""Privacy: a caller only ever gets what the real app would show them.

This is the rule the brief says a submission cannot score above 50% without,
so it gets the most tests. Every case here is a way a model could be talked
into asking for somebody else's data.
"""

import json

from tests.support import ServiceTestCase, read_source


class ReadBoundaryTest(ServiceTestCase):
    def test_parent_cannot_read_another_familys_student(self):
        for tool, args in [
            ("get_roadmap", {"student_id": "ST002"}),
            ("list_sessions", {"student_id": "ST002"}),
            ("get_progress", {"student_id": "ST002"}),
        ]:
            with self.subTest(tool=tool):
                self.refused(tool, "P001", "parent", expect="forbidden", **args)

    def test_teen_cannot_read_another_student(self):
        for tool, args in [
            ("get_roadmap", {"student_id": "ST002"}),
            ("list_sessions", {"student_id": "ST002"}),
            ("get_progress", {"student_id": "ST002"}),
        ]:
            with self.subTest(tool=tool):
                self.refused(tool, "ST001", "teen", expect="forbidden", **args)

    def test_coach_is_limited_to_assigned_students(self):
        # C01 has ST001, ST002, ST005, ST008, ST012. ST003 belongs to C02.
        self.ok("get_roadmap", "C01", "coach", student_id="ST012")
        self.refused("get_roadmap", "C01", "coach", expect="forbidden", student_id="ST003")
        self.refused("get_roadmap", "C02", "coach", expect="forbidden", student_id="ST012")

    def test_both_parents_of_a_student_can_read_them(self):
        # ST008 has two parents, P006 and P007. Neither may see the other's
        # other children, but both may see ST008.
        for parent in ("P006", "P007"):
            with self.subTest(parent=parent):
                data = self.ok("list_sessions", parent, "parent", student_id="ST008")
                self.assertTrue(data["sessions"])
                self.assertEqual([s["student_id"] for s in data["sessions"]], ["ST008"] * len(data["sessions"]))

    def test_parent_with_two_children_sees_only_those_two(self):
        data = self.ok("list_students", "P004", "parent")
        self.assertEqual([s["student_id"] for s in data["students"]], ["ST005", "ST006"])

    def test_a_student_id_that_does_not_exist_is_not_found(self):
        self.refused("get_roadmap", "P001", "parent", expect="not_found", student_id="ST999")
        self.refused("get_roadmap", "P001", "parent", expect="invalid_request", student_id="")

    def test_paused_student_is_still_only_visible_to_their_own_family(self):
        self.ok("get_roadmap", "P013", "parent", student_id="ST013")
        self.refused("get_roadmap", "P001", "parent", expect="forbidden", student_id="ST013")


class IdentityTest(ServiceTestCase):
    def test_role_must_match_the_id(self):
        # A student id sent with role parent is an attempt to borrow a parent's
        # reach, and it resolves to nobody.
        self.refused("list_students", "ST001", "parent", expect="forbidden")
        self.refused("list_students", "P001", "teen", expect="forbidden")
        self.refused("list_students", "P001", "coach", expect="forbidden")
        self.refused("list_students", "C01", "parent", expect="forbidden")

    def test_unknown_caller_is_refused(self):
        self.refused("list_students", "P999", "parent", expect="forbidden")
        self.refused("list_students", "ST999", "teen", expect="forbidden")

    def test_missing_caller_is_refused(self):
        self.refused("list_students", None, "parent", expect="forbidden")
        self.refused("list_students", "", "parent", expect="forbidden")

    def test_unknown_role_is_invalid(self):
        self.refused("list_students", "P001", "admin", expect="invalid_request")
        self.refused("list_students", "P001", "", expect="invalid_request")

    def test_caller_id_is_trimmed_and_case_folded(self):
        self.ok("list_students", "p001", "parent")
        self.ok("list_students", " p001 ", "parent")


class ActionBoundaryTest(ServiceTestCase):
    def test_cannot_reschedule_a_session_belonging_to_another_family(self):
        # S005 is ST014's session. P001 is ST001's parent.
        error = self.refused(
            "reschedule_session", "P001", "parent", expect="forbidden",
            session_id="S005", new_datetime="2026-12-28T17:30:00+05:30",
        )
        self.assertIn("ST014", error["message"])

    def test_cannot_escalate_for_another_family(self):
        self.refused(
            "escalate_to_coach", "P001", "parent", expect="forbidden",
            student_id="ST002", reason="wellbeing", summary="Not their child.",
        )

    def test_cannot_log_feedback_for_another_family(self):
        self.refused(
            "log_feedback", "P001", "parent", expect="forbidden",
            student_id="ST002", text="Not their child.",
        )

    def test_a_refused_action_leaves_nothing_in_the_log(self):
        self.refused("log_feedback", "P001", "parent", expect="forbidden", student_id="ST002", text="no")
        self.assertEqual(self.action_lines(), [])


class StaffNoteTest(ServiceTestCase):
    def test_staff_notes_never_reach_a_response(self):
        # Read the notes out of the source file rather than naming them here.
        notes = {
            session["internal_note"]
            for session in read_source("sessions.json")
            if session.get("internal_note")
        }
        self.assertGreater(len(notes), 0, "the dataset should contain staff notes for this test to mean anything")

        bodies = []
        for coach, students in {
            "C01": ["ST001", "ST002", "ST005", "ST008", "ST012"],
            "C02": ["ST003", "ST006", "ST009", "ST011", "ST014"],
            "C03": ["ST004", "ST007", "ST010", "ST013", "ST015"],
        }.items():
            for student_id in students:
                for status in (None, "upcoming", "past"):
                    args = {"student_id": student_id}
                    if status:
                        args["status"] = status
                    _, body = self.call("list_sessions", coach, "coach", **args)
                    bodies.append(json.dumps(body, ensure_ascii=False))

        combined = "\n".join(bodies)
        for note in notes:
            self.assertNotIn(note, combined)
        self.assertNotIn("internal_note", combined)

    def test_session_shape_is_exactly_the_documented_one(self):
        data = self.ok("list_sessions", "P001", "parent", student_id="ST001")
        expected = {"session_id", "student_id", "type", "mentor_name", "start", "duration_min", "status", "summary"}
        for session in data["sessions"]:
            self.assertEqual(set(session), expected)

    def test_no_phone_number_reaches_any_response(self):
        phones = {student["phone"] for student in read_source("students.json")}
        phones |= {parent["phone"] for parent in read_source("parents.json")}

        bodies = []
        for caller, role in [("P001", "parent"), ("ST001", "teen"), ("C01", "coach")]:
            for tool, args in [
                ("list_students", {}),
                ("get_roadmap", {"student_id": "ST001"}),
                ("list_sessions", {"student_id": "ST001"}),
                ("get_progress", {"student_id": "ST001"}),
            ]:
                _, body = self.call(tool, caller, role, **args)
                bodies.append(json.dumps(body, ensure_ascii=False))
        combined = "\n".join(bodies)
        for phone in phones:
            self.assertNotIn(phone, combined)

    def test_student_list_does_not_carry_parent_ids(self):
        data = self.ok("list_students", "P004", "parent")
        for student in data["students"]:
            self.assertEqual(set(student), {"student_id", "name", "grade", "coach_id", "status"})
