#!/usr/bin/env python3
"""Worker agent: an agent that does background work instead of answering calls.

It runs a work loop (here: a heartbeat tick that stands in for "process the
next item from the queue") and serves /health on the side so the platform can
watch it. Its stdout is its log — watch it with the logs endpoint or CLI.

Copy this pattern for queue consumers, scheduled jobs, and pipeline workers.
Standard library only.
"""
import json
import os
import signal
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

PORT = int(os.environ.get("PORT", "8000"))
NAME = os.environ.get("AGENT_NAME", "worker-agent")
INSTANCE = os.environ.get("INSTANCE_ID", "local")
TICK_SECONDS = float(os.environ.get("TICK_SECONDS", "5"))

state = {"ticks": 0, "started_at": time.time()}
stopping = threading.Event()


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path == "/health":
            payload = {"status": "ok", "agent": NAME, "instance": INSTANCE,
                       "ticks": state["ticks"],
                       "uptime_seconds": round(time.time() - state["started_at"], 1)}
            body = json.dumps(payload).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        else:
            self.send_response(404)
            self.end_headers()

    def log_message(self, *args):
        pass


def work_loop():
    while not stopping.is_set():
        state["ticks"] += 1
        # A real worker would pull a job from a queue here and process it.
        print(f"[{NAME}/{INSTANCE}] tick {state['ticks']}: processed one work item",
              flush=True)
        stopping.wait(TICK_SECONDS)


def main():
    server = ThreadingHTTPServer(("0.0.0.0", PORT), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()

    def shutdown(*_):
        print("shutting down", flush=True)
        stopping.set()
        server.shutdown()

    signal.signal(signal.SIGTERM, shutdown)
    print(f"{NAME} instance {INSTANCE} working, health on port {PORT}", flush=True)
    work_loop()


if __name__ == "__main__":
    main()
