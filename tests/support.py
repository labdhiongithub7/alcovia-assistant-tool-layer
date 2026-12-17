"""A real HTTP server on a throwaway copy of the data, for every test class.

The graders call the service over HTTP, so the tests do too. Each test class
gets its own dataset copy and its own action log, and every test starts from
a reset, so no test depends on the order the others ran in.
"""

import json
import os
import shutil
import tempfile
import threading
import unittest
from http.server import ThreadingHTTPServer
from urllib import error, request

from app.server import Handler, Service
from tests.paths import REPO_ROOT, SOURCE_DATA, read_source  # noqa: F401


class ServiceTestCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp(prefix="alcovia-tests-")
        cls.data_dir = os.path.join(cls.tmp, "data")
        shutil.copytree(SOURCE_DATA, cls.data_dir)
        cls.action_log = os.path.join(cls.tmp, "actions_log.jsonl")
        cls.service = Service(cls.data_dir, cls.action_log)
        Handler.service = cls.service

        cls.httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        cls.port = cls.httpd.server_address[1]
        cls.thread = threading.Thread(target=cls.httpd.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown()
        cls.httpd.server_close()
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def setUp(self):
        self.reset()

    # ------------------------------------------------------------- plumbing

    def post(self, path, payload=None, raw=None):
        body = raw if raw is not None else json.dumps(payload or {}).encode("utf-8")
        req = request.Request(
            f"http://127.0.0.1:{self.port}{path}",
            data=body,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with request.urlopen(req, timeout=10) as response:
                return response.status, json.loads(response.read().decode("utf-8"))
        except error.HTTPError as err:
            return err.code, json.loads(err.read().decode("utf-8"))

    def get(self, path):
        req = request.Request(f"http://127.0.0.1:{self.port}{path}", method="GET")
        try:
            with request.urlopen(req, timeout=10) as response:
                return response.status, json.loads(response.read().decode("utf-8"))
        except error.HTTPError as err:
            return err.code, json.loads(err.read().decode("utf-8"))

    def reset(self):
        status, body = self.post("/reset")
        self.assertEqual(status, 200)
        self.assertTrue(body["ok"])

    def call(self, tool, caller_id, role, **args):
        return self.post(f"/tools/{tool}", {"caller_id": caller_id, "role": role, "args": args})

    # ------------------------------------------------------------- helpers

    def ok(self, tool, caller_id, role, **args):
        """Call a tool that should succeed and return its data."""
        status, body = self.call(tool, caller_id, role, **args)
        self.assertEqual(status, 200, body)
        self.assertTrue(body.get("ok"), f"{tool} was refused: {body}")
        return body["data"]

    def refused(self, tool, caller_id, role, expect=None, **args):
        """Call a tool that should be refused and return the error."""
        status, body = self.call(tool, caller_id, role, **args)
        self.assertEqual(status, 200, body)
        self.assertFalse(body.get("ok"), f"{tool} unexpectedly succeeded: {body}")
        self.assertIn("error", body)
        self.assertNotIn("data", body, "a refusal must not carry data")
        code = body["error"]["code"]
        self.assertIn(code, ("forbidden", "not_found", "invalid_request", "needs_clarification"))
        self.assertTrue(body["error"]["message"])
        if expect is not None:
            self.assertEqual(code, expect, body["error"]["message"])
        return body["error"]

    def action_lines(self):
        if not os.path.exists(self.action_log):
            return []
        with open(self.action_log, encoding="utf-8") as handle:
            return [json.loads(line) for line in handle if line.strip()]
