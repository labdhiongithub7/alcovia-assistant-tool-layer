"""The contract the graders' script relies on: the envelope, GET /tools, and
the one example call per tool that the brief supplies."""

import json
import os

from tests.support import ServiceTestCase, read_source

TOOL_NAMES = [
    "list_students",
    "get_roadmap",
    "list_sessions",
    "get_progress",
    "search_faqs",
    "reschedule_session",
    "escalate_to_coach",
    "log_feedback",
]


class ToolListTest(ServiceTestCase):
    def test_get_tools_lists_exactly_the_eight_tools(self):
        status, body = self.get("/tools")
        self.assertEqual(status, 200)
        self.assertTrue(body["ok"])
        names = [tool["name"] for tool in body["data"]["tools"]]
        self.assertEqual(sorted(names), sorted(TOOL_NAMES))

    def test_every_tool_has_a_schema_a_model_can_use(self):
        _, body = self.get("/tools")
        for tool in body["data"]["tools"]:
            with self.subTest(tool=tool["name"]):
                schema = tool["input_schema"]
                self.assertEqual(schema["type"], "object")
                self.assertIn("properties", schema)
                self.assertIn("required", schema)
                # Every required argument must also be described, or a model
                # cannot know what to put in it.
                for name in schema["required"]:
                    self.assertIn(name, schema["properties"])
                for name, prop in schema["properties"].items():
                    self.assertIn("type", prop)
                    self.assertTrue(prop.get("description"), f"{tool['name']}.{name} has no description")
                self.assertGreater(len(tool["description"]), 120, "description too thin to choose a tool from")

    def test_tool_list_does_not_expose_data(self):
        _, body = self.get("/tools")
        text = json.dumps(body)
        for student in read_source("students.json"):
            self.assertNotIn(student["name"], text)
            self.assertNotIn(student["phone"], text)


class EnvelopeTest(ServiceTestCase):
    def test_success_has_data_and_no_error(self):
        status, body = self.call("list_students", "P001", "parent")
        self.assertEqual(status, 200)
        self.assertEqual(set(body), {"ok", "data"})
        self.assertTrue(body["ok"])

    def test_refusal_has_error_and_no_data(self):
        status, body = self.call("get_roadmap", "P001", "parent", student_id="ST002")
        self.assertEqual(status, 200)
        self.assertEqual(set(body), {"ok", "error"})
        self.assertEqual(set(body["error"]), {"code", "message"})

    def test_unknown_tool_is_a_refusal_not_a_crash(self):
        status, body = self.post("/tools/delete_everything", {"caller_id": "P001", "role": "parent"})
        self.assertEqual(status, 200)
        self.assertFalse(body["ok"])
        self.assertEqual(body["error"]["code"], "not_found")

    def test_unknown_route_is_404(self):
        status, body = self.post("/tools", {"caller_id": "P001", "role": "parent"})
        self.assertEqual(status, 404)
        self.assertFalse(body["ok"])

    def test_body_that_is_not_json_is_refused(self):
        status, body = self.post("/tools/list_students", raw=b"this is not json")
        self.assertEqual(status, 200)
        self.assertFalse(body["ok"])
        self.assertEqual(body["error"]["code"], "invalid_request")

    def test_missing_args_is_treated_as_empty(self):
        status, body = self.post("/tools/list_students", {"caller_id": "P001", "role": "parent"})
        self.assertEqual(status, 200)
        self.assertTrue(body["ok"])

    def test_args_must_be_an_object(self):
        status, body = self.post(
            "/tools/list_students", {"caller_id": "P001", "role": "parent", "args": ["ST001"]}
        )
        self.assertEqual(status, 200)
        self.assertEqual(body["error"]["code"], "invalid_request")

    def test_unknown_argument_is_refused_rather_than_ignored(self):
        # A model that writes date_from instead of from must not silently get
        # the whole history back.
        error = self.refused(
            "get_progress", "P001", "parent", expect="invalid_request", student_id="ST001", date_from="2026-11-01"
        )
        self.assertIn("from", error["message"])


class SampleCallsTest(ServiceTestCase):
    """Replay data/sample_calls.json, the one worked example per tool."""

    def test_every_sample_call_gets_the_documented_response(self):
        samples = read_source("sample_calls.json")
        self.assertEqual(len(samples), 8)
        for sample in samples:
            with self.subTest(tool=sample["tool"]):
                status, body = self.post(f"/tools/{sample['tool']}", sample["request"])
                self.assertEqual(status, 200)
                if sample["tool"] == "search_faqs":
                    # The brief's own note on this sample: the right entry has
                    # to come first and entries the caller should not get have
                    # to be absent, but other relevant entries after it are
                    # fine. So the expected results must be a prefix.
                    expected = sample["response"]["data"]["results"]
                    actual = body["data"]["results"]
                    self.assertEqual(actual[: len(expected)], expected)
                    self.assertGreaterEqual(len(actual), len(expected))
                    continue
                self.assertEqual(body, sample["response"])

    def test_reset_between_replays_keeps_the_ids_reproducible(self):
        samples = read_source("sample_calls.json")
        for _ in range(2):
            self.reset()
            escalate = next(s for s in samples if s["tool"] == "escalate_to_coach")
            _, body = self.post("/tools/escalate_to_coach", escalate["request"])
            self.assertEqual(body["data"]["task"]["task_id"], "T-0001")


class ResetTest(ServiceTestCase):
    def test_reset_restores_a_moved_session(self):
        self.ok("reschedule_session", "P014", "parent", session_id="S005", new_datetime="2026-12-28T17:30:00+05:30")
        moved = self.ok("list_sessions", "P014", "parent", student_id="ST014", status="upcoming")
        self.assertIn("2026-12-28T17:30:00+05:30", [s["start"] for s in moved["sessions"]])

        self.reset()

        restored = self.ok("list_sessions", "P014", "parent", student_id="ST014", status="upcoming")
        self.assertIn("2026-12-29T16:30:00+05:30", [s["start"] for s in restored["sessions"]])
        self.assertNotIn("2026-12-28T17:30:00+05:30", [s["start"] for s in restored["sessions"]])

    def test_reset_clears_the_action_log(self):
        self.ok("log_feedback", "ST010", "teen", student_id="ST010", text="A note before the reset.")
        self.assertEqual(len(self.action_lines()), 1)
        self.reset()
        self.assertEqual(self.action_lines(), [])
