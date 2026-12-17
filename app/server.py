"""HTTP in front of the tools.

POST /tools/<name>   call a tool
GET  /tools          the tool list a model reads
POST /reset          restore the original data and clear the action log

Every tool outcome, including a refusal, comes back as HTTP 200 with an
{ok: false, error: {...}} body. A refusal is a normal answer from a tool, not
a transport failure, and a client should not have to tell the two apart.
"""

from __future__ import annotations

import json
import os
import sys
import threading
import traceback
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse

from . import policy
from .data import Dataset
from .errors import ToolError
from .tool_specs import ERROR_CODES, TOOL_SPECS
from .tools import TOOLS

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_DIR = os.environ.get("ALCOVIA_DATA_DIR", os.path.join(HERE, "data"))
ACTION_LOG = os.environ.get("ALCOVIA_ACTION_LOG", os.path.join(HERE, "actions_log.jsonl"))


class Service:
    """One dataset, one lock. Small enough that a database would be noise."""

    def __init__(self, data_dir=DATA_DIR, action_log=ACTION_LOG):
        self.data_dir = data_dir
        self.action_log = action_log
        self.dataset = Dataset(data_dir, action_log)
        self.lock = threading.Lock()

    def call(self, tool_name, payload):
        with self.lock:
            try:
                return self._call(tool_name, payload)
            except ToolError as err:
                return {"ok": False, "error": {"code": err.code, "message": err.message}}

    def _call(self, tool_name, payload):
        tool = TOOLS.get(tool_name)
        if tool is None:
            raise ToolError("not_found", f"There is no tool called '{tool_name}'. GET /tools lists them.")

        if not isinstance(payload, dict):
            raise ToolError("invalid_request", "The request body must be a JSON object.")

        caller = policy.resolve_caller(self.dataset, payload.get("caller_id"), payload.get("role"))
        args = payload.get("args")
        if args is None:
            args = {}
        if not isinstance(args, dict):
            raise ToolError("invalid_request", "args must be a JSON object.")

        return {"ok": True, "data": tool(self.dataset, caller, args)}

    def reset(self):
        with self.lock:
            self.dataset.load()
            return {"ok": True, "data": {"reset": True, "now": self.dataset.now.isoformat()}}

    def tool_list(self):
        return {
            "ok": True,
            "data": {
                "tools": TOOL_SPECS,
                "calling": {
                    "endpoint": "POST /tools/<tool_name>",
                    "request": {"caller_id": "P007", "role": "parent", "args": {}},
                    "note": (
                        "caller_id and role are the signed-in person; they are not arguments. "
                        "Every answer is either {ok: true, data: ...} or "
                        "{ok: false, error: {code, message}}."
                    ),
                },
                "error_codes": ERROR_CODES,
            },
        }


class Handler(BaseHTTPRequestHandler):
    service: Service = None  # set by run()
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt, *args):  # keep the console readable
        pass

    def _send(self, status, body):
        raw = json.dumps(body, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def _read_json(self):
        length = int(self.headers.get("Content-Length") or 0)
        if length <= 0:
            return {}
        raw = self.rfile.read(length)
        try:
            return json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            raise ToolError("invalid_request", "The request body is not valid JSON.")

    def do_GET(self):
        path = urlparse(self.path).path.rstrip("/") or "/"
        if path == "/tools":
            return self._send(200, self.service.tool_list())
        if path == "/health":
            return self._send(200, {"ok": True, "data": {"status": "up", "now": self.service.dataset.now.isoformat()}})
        if path == "/":
            return self._send(
                200,
                {
                    "ok": True,
                    "data": {
                        "service": "Alcovia assistant tool layer",
                        "tools": "/tools",
                        "call": "POST /tools/<tool_name>",
                        "reset": "POST /reset",
                    },
                },
            )
        return self._send(404, {"ok": False, "error": {"code": "not_found", "message": f"No route for GET {path}."}})

    def do_POST(self):
        path = urlparse(self.path).path.rstrip("/") or "/"
        try:
            payload = self._read_json()
        except ToolError as err:
            return self._send(200, {"ok": False, "error": {"code": err.code, "message": err.message}})

        if path == "/reset":
            return self._send(200, self.service.reset())

        if path.startswith("/tools/"):
            name = path[len("/tools/"):]
            if not name or "/" in name:
                return self._send(
                    200,
                    {"ok": False, "error": {"code": "not_found", "message": f"No tool at POST {path}."}},
                )
            try:
                return self._send(200, self.service.call(name, payload))
            except Exception:
                traceback.print_exc()
                return self._send(
                    500,
                    {
                        "ok": False,
                        "error": {
                            "code": "internal_error",
                            "message": "The tool failed unexpectedly. This is a bug in the service, not in the request.",
                        },
                    },
                )

        return self._send(404, {"ok": False, "error": {"code": "not_found", "message": f"No route for POST {path}."}})


def run(host="0.0.0.0", port=None):
    port = int(port if port is not None else os.environ.get("PORT", 8000))
    Handler.service = Service()
    server = ThreadingHTTPServer((host, port), Handler)
    dataset = Handler.service.dataset
    print(f"Alcovia tool service on http://{host}:{port}  (now = {dataset.now.isoformat()})", file=sys.stderr)
    for warning in dataset.warnings:
        print(f"  data note: {warning}", file=sys.stderr)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
