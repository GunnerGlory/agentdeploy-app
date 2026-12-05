# The agent contract

Any program can run on AgentDeploy — any language, any framework — as long
as it keeps four promises. This page is the whole contract. The two example
agents (`examples/agents/`) follow it and are good starting points to copy.

## The four promises

### 1. Listen on the port you are given

When the platform starts your agent, it sets the `PORT` environment
variable. Your agent must listen on that port.

Why: the platform runs many copies side by side, so it — not the agent —
picks the port. Inside Docker, `PORT` is the port you configured at
registration; on the host (process runtime) it is the assigned host port.
Either way: read `PORT`, fall back to a default for local runs, and you are
done.

### 2. Answer health checks

Your agent must expose an HTTP endpoint that returns **200** when it is
ready to work. By default the platform polls `GET /health`, but you can name
a different path when you register the agent (`health_path`).

Rules of thumb:

- Return 200 only when you can actually do work (database connected, model
  loaded, queue reachable). A health endpoint that always says "fine" is
  worse than none — the platform will route trust to a broken copy.
- Keep it fast (well under a second) and cheap; it is called every few
  seconds.
- A good body: `{"status": "ok"}` plus anything useful for debugging, like
  uptime or a queue depth.

### 3. Shut down cleanly on SIGTERM

When the platform stops or restarts your agent, it sends `SIGTERM` first
(and `SIGKILL` a few seconds later if you are still alive). On SIGTERM:

- stop taking new work,
- finish or safely abandon the work in hand,
- exit.

Agents that ignore SIGTERM get hard-killed mid-task. Agents that handle it
make restarts and deploys painless.

### 4. Log to stdout

Write logs to standard output (and errors to standard error). The platform
captures them and serves them back through the logs API and CLI. Do not
write log files of your own inside the instance — instances are disposable,
and their files disappear with them.

Plain text is fine. JSON lines are better if anything will parse them.

## What the platform gives your agent

Environment variables set for every instance:

| Variable | Meaning |
| --- | --- |
| `PORT` | The port to listen on (see promise 1) |
| `AGENT_NAME` | The registered name of the agent |
| `AGENT_ID` | The agent's unique id |
| `DEPLOYMENT_ID` | Which deployment this copy belongs to |
| `INSTANCE_ID` | This copy's unique id |
| `INSTANCE_INDEX` | This copy's number: 0, 1, 2, … |

Plus whatever `env` you set on the agent registration and on the deployment
(deployment values win). That is the right place for configuration and for
*references* to secrets — pass secret values themselves only if you accept
they will be visible in the store and process list; see
[Security](security.md).

Use `INSTANCE_INDEX` when copies need to divide work between themselves —
for example, copy *i* handles shard *i* of a queue. Use `INSTANCE_ID` in
log lines so you can trace one copy.

## Keep instances stateless

Instances are replaced without ceremony when they crash, get rescheduled,
or are scaled away. So:

- **Do not keep the only copy of anything on local disk or in memory.**
  Sessions, results, and queues belong in a database, object store, or
  message queue that all copies share.
- **Expect duplicates.** Two copies may briefly run during a restart. Work
  items should be safe to process twice (idempotent), or claimed atomically
  from a shared queue.
- **Start fast.** The platform gives new instances a 3-second grace period
  before health checks count, but fast starts make every recovery faster.
  Load big models lazily or during startup before answering health checks —
  never answer "healthy" before you truly are (promise 2).

## A minimal agent (Python, standard library only)

This is the complete pattern — the echo agent in `examples/agents/` is this,
plus an `/invoke` endpoint:

```python
import json, os, signal, threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

PORT = int(os.environ.get("PORT", "8000"))

class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path == "/health":
            body = json.dumps({"status": "ok"}).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        else:
            self.send_response(404); self.end_headers()

server = ThreadingHTTPServer(("0.0.0.0", PORT), Handler)
signal.signal(signal.SIGTERM,
              lambda *_: threading.Thread(target=server.shutdown, daemon=True).start())
server.serve_forever()
```

Notes:

- `shutdown()` is called from a helper thread on purpose: calling it from
  the signal handler's own thread deadlocks, because `serve_forever()` runs
  there.
- A background worker (no incoming calls) still needs the health endpoint —
  run the HTTP server in a side thread and do the work in the main loop.
  See `examples/agents/worker_agent/agent.py`.

## Registering your agent

Process runtime (a command):

```bash
curl -X POST localhost:8080/agents -H 'Content-Type: application/json' -d '{
  "name": "my-agent",
  "command": ["python3", "agents/my_agent.py"],
  "port": 8000,
  "health_path": "/health",
  "env": {"MODEL": "small", "LOG_LEVEL": "info"}
}'
```

Docker runtime (an image). Build the image first
(`docker build -t my-agent:latest .`), then:

```bash
curl -X POST localhost:8080/agents -H 'Content-Type: application/json' -d '{
  "name": "my-agent",
  "image": "my-agent:latest",
  "port": 8000
}'
```

Then deploy it like any other agent — see the
[API reference](api-reference.md).
