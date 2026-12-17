#!/usr/bin/env python3
"""Start the Alcovia assistant tool service.

    python3 server.py            # http://0.0.0.0:8000
    python3 server.py --port 9000

No dependencies outside the Python standard library.
"""

import argparse

from app.server import run

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Alcovia assistant tool layer")
    parser.add_argument("--host", default="0.0.0.0", help="interface to bind (default 0.0.0.0)")
    parser.add_argument("--port", type=int, default=None, help="port (default $PORT or 8000)")
    options = parser.parse_args()
    run(options.host, options.port)
