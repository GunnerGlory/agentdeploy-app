# Architecture

This page explains how AgentDeploy is put together and why. If you just want
to *use* it, [Getting started](getting-started.md) is enough. If you are
going to run it in production, extend it, or debug it, read on.

## The shape of the system

```
        ┌──────────────┐        ┌──────────────┐
        │   You / CLI  │        │  Monitoring  │
        └──────┬───────┘        └──────▲───────┘
               │ HTTP                  │ /metrics, logs
        ┌──────▼───────────────────────┴───────┐
        │           Control plane (API)        │
        │  FastAPI app — agentdeploy/main.py   │
        │                                      │
        │   ┌────────────┐   ┌──────────────┐  │
        │   │ Orchestr-  │   │    Store     │  │
        │   │ ator       │◄─►│  (SQLite)    │  │
        │   │ (reconcile │   │ agents,      │  │
        │   │  loop)     │   │ deployments, │  │
        │   └─────┬──────┘   │ instances    │  │
        │         │          └──────────────┘  │
        └─────────┼────────────────────────────┘
                  │ start / stop / logs
        ┌─────────▼────────────────────────────┐
        │              Runtime                 │
        │   process runtime  │  docker runtime │
        └─────────┬────────────────────────────┘
                  │
        ┌─────────▼────────────────────────────┐
        │  Agent instances (your programs)     │
        │  inst 0        inst 1        inst 2  │
        └──────────────────────────────────────┘
```

There is exactly **one control plane process**. It holds the API, the
reconcile loop, and the store. That is a deliberate choice: one process is
easy to run, easy to back up, and easy to reason about. The trade-off is
that the control plane is a single point of failure — if it stops, running
instances keep running (they are independent processes/containers), but
nothing heals or scales until it is back. See [Roadmap](roadmap.md) for the
high-availability direction.

## The components

### API (`agentdeploy/main.py`)

A FastAPI application. It does three things: validates requests, reads and
writes the store, and asks the orchestrator to reconcile after any change.
It contains no scheduling or process logic of its own. Interactive docs are
served at `/docs`.

Authentication is a single FastAPI dependency (`agentdeploy/auth.py`) that
checks the `X-API-Key` header on every route except `/health` and `/`.

### Orchestrator (`agentdeploy/orchestrator.py`)

The brain. It owns the reconcile loop (see [Concepts](concepts.md)) and the
four mutating operations: reconcile, stop, restart, delete. All of them take
a lock, so the timer-driven loop and API-triggered reconciles can never
fight each other.

Two details worth knowing:

- **Startup grace period.** A brand-new instance is not health-checked for
  its first 3 seconds, so slow-starting agents are not punished for booting.
- **Two kinds of failure, two responses.** A *dead* process is marked
  `exited` and a fresh instance replaces it. A *live but unhealthy* process
  (answers nothing on its health endpoint) is restarted in place, and its
  restart count goes up — a rising restart count is your signal that an
  agent is sick, not just unlucky.

### Store (`agentdeploy/store.py`)

SQLite, one table per record type, each record stored as JSON. SQLite in
WAL mode handles this workload comfortably (a handful of writes per
reconcile pass) and gives us transactions and durability with zero
operations. The `Store` class is the only code that speaks SQL, so moving
to Postgres later is a one-file change.

State on disk:

```
data/
  agentdeploy.db     agents, deployments, instances
  logs/
    inst_<id>.log    stdout+stderr of each process-runtime instance
```

### Runtimes (`agentdeploy/runtime.py`)

A runtime is four operations — `start`, `stop`, `is_running`, `logs` —
implemented twice:

- **ProcessRuntime** starts agents with `subprocess.Popen` in their own
  session (so stopping the control plane does not kill your agents, and
  vice versa), captures their output to per-instance log files, and tracks
  them by pid.
- **DockerRuntime** shells out to the Docker CLI: `docker run -d` with a
  published port and resource limits, `docker rm -f` to stop,
  `docker inspect` for liveness, `docker logs` for logs. Container names
  are `agentdeploy-<instance-id>`, so you can find them with plain
  `docker ps`.

Everything above the runtime — API, orchestrator, store — is identical for
both. A third runtime (for example, Kubernetes pods) only has to implement
the same four operations.

### CLI (`agentdeploy/cli.py`)

A thin httpx client over the API. It holds no state and no logic; if the CLI
can do it, so can curl.

## A request, end to end

`POST /deployments {agent_id: "echo-agent", replicas: 2}`

1. The API checks the API key, validates the body, and confirms the agent
   exists.
2. It writes a `Deployment` record (status `pending`) to the store.
3. It calls `orchestrator.reconcile_deployment`, which starts two
   instances through the runtime, assigning each a free host port and
   environment (`PORT`, `AGENT_NAME`, `INSTANCE_ID`, `INSTANCE_INDEX`, plus
   the agent's and deployment's env merged together).
4. The API returns the deployment and its instances.
5. The background loop keeps reconciling: within a few seconds both
   instances pass health checks and the deployment flips to `running`.

## Ports

The control plane listens on `AGENTDEPLOY_PORT` (default 8080). Instances
get host ports upward from `AGENTDEPLOY_BASE_PORT` (default 9000), skipping
any port that is already taken. Inside Docker, the agent keeps its own
configured port and Docker publishes it on the host port.

## Failure modes, honestly

| Failure | What happens |
| --- | --- |
| An instance crashes | Detected on the next reconcile; replaced automatically |
| An instance hangs (alive, not answering) | Health check fails; restarted in place; restart count grows |
| An agent's start command is wrong | Instance marked `exited`, deployment `failed`/`degraded`; the error is in the control plane log |
| The control plane restarts | Instances keep running; on startup the loop re-adopts them (process runtime re-attaches by pid) and keeps reconciling |
| The host reboots | Process-runtime instances are gone; the control plane (if restarted, e.g. by systemd/Compose) replaces them. Docker-runtime containers stay stopped (`--restart no`) and are likewise replaced |
| The disk fills up | Log files grow unbounded — rotate them; see [Operations](operations.md) |

## Design principles

- **Declare intent, then reconcile.** Users state desired state; the system
  converges to it. No imperative "start this, then that" scripts.
- **One writer, one store.** All state changes flow through the control
  plane and land in one database file you can back up by copying it.
- **Boring technology.** SQLite, subprocess, the Docker CLI, FastAPI. Every
  piece is debuggable with tools you already have.
- **The truth is in the store.** Statuses are recomputed from what is
  actually running on every reconcile pass, not cached from what we hoped
  would happen.
