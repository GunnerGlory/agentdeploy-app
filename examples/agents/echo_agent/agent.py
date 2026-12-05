#!/usr/bin/env python3
"""Echo agent: the smallest useful agent.

It answers health checks, echoes back whatever you POST to /echo, and replies
to /invoke like a (very simple) chat agent. It exists so you can see the whole
platform work end to end, and copy it as the starting point for a real agent.

The agent contract (docs/agent-contract.md) in short:
- Listen on the port in the PORT environment variable.
- Answer GET /health with HTTP 200.
- Shut down cleanly when you get SIGTERM.

Standard library only — no dependencies to install.
"""
import json
import os
import signal
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

PORT = int(os.environ.get("PORT", "8000"))
NAME = os.environ.get("AGENT_NAME", "echo-agent")
INSTANCE = os.environ.get("INSTANCE_ID", "local")


class Handler(BaseHTTPRequestHandler):
    def _send(self, code: int, payload: dict):
        body = json.dumps(payload).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _read_json(self) -> dict:
        length = int(self.headers.get("Content-Length") or 0)
        if not length:
            return {}
        try:
            return json.loads(self.rfile.read(length) or b"{}")
        except json.JSONDecodeError:
            return {}

    def do_GET(self):
        if self.path == "/health":
            self._send(200, {"status": "ok", "agent": NAME, "instance": INSTANCE})
        elif self.path == "/":
            self._send(200, {"agent": NAME, "instance": INSTANCE,
                             "endpoints": ["/health", "/echo", "/invoke"]})
        else:
            self._send(404, {"error": "not found"})

    def do_POST(self):
        body = self._read_json()
        if self.path == "/echo":
            self._send(200, {"agent": NAME, "instance": INSTANCE, "you_sent": body})
        elif self.path == "/invoke":
            message = str(body.get("message", ""))
            self._send(200, {"agent": NAME, "instance": INSTANCE,
                             "reply": f"Echo: {message}" if message else "Say something and I will echo it."})
        else:
            self._send(404, {"error": "not found"})

    def log_message(self, fmt, *args):  # keep stdout clean; platform captures logs
        sys.stdout.write("%s - %s\n" % (self.address_string(), fmt % args))
        sys.stdout.flush()


def main():
    server = ThreadingHTTPServer(("0.0.0.0", PORT), Handler)

    def _shutdown(*_):
        # shutdown() must be called from a different thread than
        # serve_forever(), otherwise it deadlocks.
        print("shutting down", flush=True)
        threading.Thread(target=server.shutdown, daemon=True).start()

    signal.signal(signal.SIGTERM, _shutdown)
    print(f"{NAME} instance {INSTANCE} listening on port {PORT}", flush=True)
    server.serve_forever()


if __name__ == "__main__":
    main()
