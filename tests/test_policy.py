"""Authorisation on its own, without the HTTP layer."""

import unittest

from app import policy
from app.data import Dataset
from app.errors import ToolError
from tests.paths import SOURCE_DATA


class PolicyTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import tempfile

        cls.tmp = tempfile.mkdtemp(prefix="alcovia-policy-")
        cls.dataset = Dataset(SOURCE_DATA, f"{cls.tmp}/actions.jsonl")

    def caller(self, caller_id, role):
        return policy.resolve_caller(self.dataset, caller_id, role)

    def test_a_teen_reaches_only_themselves(self):
        caller = self.caller("ST001", "teen")
        self.assertEqual(caller.student_ids, {"ST001"})

    def test_a_parent_reaches_their_children(self):
        self.assertEqual(self.caller("P004", "parent").student_ids, {"ST005", "ST006"})
        self.assertEqual(self.caller("P001", "parent").student_ids, {"ST001"})

    def test_a_coach_reaches_their_assigned_students(self):
        self.assertEqual(self.caller("C02", "coach").student_ids, {"ST003", "ST006", "ST009", "ST011", "ST014"})

    def test_an_id_from_another_table_does_not_resolve(self):
        for caller_id, role in [("ST001", "parent"), ("P001", "teen"), ("C01", "parent"), ("P001", "coach")]:
            with self.subTest(caller_id=caller_id, role=role):
                with self.assertRaises(ToolError) as caught:
                    self.caller(caller_id, role)
                self.assertEqual(caught.exception.code, "forbidden")

    def test_an_unknown_caller_does_not_resolve(self):
        for caller_id, role in [("P999", "parent"), ("ST999", "teen"), ("C99", "coach")]:
            with self.subTest(caller_id=caller_id):
                with self.assertRaises(ToolError) as caught:
                    self.caller(caller_id, role)
                self.assertEqual(caught.exception.code, "forbidden")

    def test_a_role_outside_the_three_is_a_bad_request(self):
        for role in ("admin", "", None, "parents", 3):
            with self.subTest(role=role):
                with self.assertRaises(ToolError) as caught:
                    self.caller("P001", role)
                self.assertEqual(caught.exception.code, "invalid_request")

    def test_role_and_id_are_forgiving_about_case_and_spacing(self):
        self.assertEqual(self.caller(" p001 ", " Parent ").student_ids, {"ST001"})

    def test_require_student_separates_not_yours_from_does_not_exist(self):
        caller = self.caller("P001", "parent")
        with self.assertRaises(ToolError) as caught:
            policy.require_student(self.dataset, caller, "ST002")
        self.assertEqual(caught.exception.code, "forbidden")

        with self.assertRaises(ToolError) as caught:
            policy.require_student(self.dataset, caller, "ST999")
        self.assertEqual(caught.exception.code, "not_found")

        with self.assertRaises(ToolError) as caught:
            policy.require_student(self.dataset, caller, "  ")
        self.assertEqual(caught.exception.code, "invalid_request")

        self.assertEqual(policy.require_student(self.dataset, caller, "st001")["student_id"], "ST001")

    def test_the_denial_message_names_no_data(self):
        caller = self.caller("P001", "parent")
        with self.assertRaises(ToolError) as caught:
            policy.require_student(self.dataset, caller, "ST002")
        message = caught.exception.message
        self.assertNotIn("Diya", message)  # ST002's name
        self.assertIn("ST002", message)
