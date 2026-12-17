"""Where the fixture data lives. Kept apart from support.py so the data and
policy unit tests can run without the HTTP server."""

import json
import os

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SOURCE_DATA = os.path.join(REPO_ROOT, "data")


def read_source(name):
    with open(os.path.join(SOURCE_DATA, name), encoding="utf-8") as handle:
        return json.load(handle)
