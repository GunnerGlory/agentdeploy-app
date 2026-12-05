# Development

Working on AgentDeploy itself: setup, layout, tests, and how to extend it.

## Setup

```bash
make install     # .venv + dependencies + pytest
make test        # run the suite
make run         # run the control plane (process runtime)
make demo        # end-to-end smoke test against a throwaway server
```

Requirements: Python 3.11+. Docker only if you are working on the Docker
runtime or the Compose setup.

## Layout

```
agentdeploy/
  main.py           FastAPI app: routes, request/response wiring
  orchestrator.py   the reconcile loop and the mutating operations
  runtime.py        ProcessRuntime and DockerRuntime (start/stop/is_running/logs)
  store.py          SQLite persistence — the only file that speaks SQL
  models.py         pydantic records shared by API, store, orchestrator
  config.py         Settings from AGENTDEPLOY_* environment variables
  auth.py           the X-API-Key dependency
  logging_config.py JSON/text log formatting
  cli.py            agentdeploy-cli, a thin client over the API
examples/agents/    echo_agent and worker_agent — contract examples
tests/              pytest suite
scripts/demo.py     the same flow as `make demo`
```

Dependency direction is strict: `main` → `orchestrator` → `runtime` +
`store` → `models`. Nothing reaches sideways; if you feel the urge, you
probably want a new method on the orchestrator.

## Tests

```bash
make test                    # everything
.venv/bin/python -m pytest tests/test_orchestrator.py -q
```

The suite is deliberately honest: orchestrator and API tests start **real**
echo-agent subprocesses and reconcile against them — no mocks of the
runtime — so a green suite means the loop actually works. Each test gets a
temporary data directory and its own base port, so tests cannot collide
with each other or with anything else on the machine.

Things worth knowing before you "fix" a flaky-looking test:

- New instances get a 3-second startup grace period before health checks
  count (`STARTUP_GRACE_SECONDS` in `orchestrator.py`).
- Killing a process and reconciling in the same instant races: the corpse
  can look "alive but unhealthy" for a few milliseconds and get restarted
  in place instead of replaced. The orchestrator re-checks liveness before
  an in-place restart; tests that kill processes should still allow a
  short settle time (~0.5 s).

## Code style

- Plain, boring Python. Type hints on public functions, pydantic models at
  boundaries, dicts inside.
- Comments explain *why*, in the same plain language as the docs.
- No new runtime dependencies without a very good reason — the current
  four (FastAPI, Uvicorn, Pydantic, httpx) are the budget.

## Extending the platform

### Add a runtime

Implement four operations with the same signatures as `ProcessRuntime`
(see `runtime.py`):

```python
class MyRuntime:
    name = "myruntime"
    def start(self, agent, dep, inst, env) -> str: ...   # returns a handle
    def stop(self, inst) -> None: ...
    def is_running(self, inst) -> bool: ...
    def logs(self, inst, tail=100) -> str: ...
```

Register it in `build_runtime`, add its name to the config docs, and write
tests that exercise the orchestrator against it. A Kubernetes runtime
(creating one pod per instance) is the most wanted addition — see the
[roadmap](roadmap.md).

### Add an endpoint

1. Add or reuse a model in `models.py`.
2. Add the route in `main.py`; keep logic out of the route — call the
   store or the orchestrator.
3. If it changes state, reconcile before responding, like `scale` does.
4. Document it in `docs/api-reference.md` and cover it in
   `tests/test_api.py`.

### Add a setting

1. Add the field to `Settings` in `config.py` with a sane default.
2. Read it from the matching `AGENTDEPLOY_*` variable in `load_settings`.
3. Document it in `docs/configuration.md` and `.env.example`.

## Release checklist

1. `make test` green; `make demo` prints `Demo OK`.
2. Bump the version in `pyproject.toml` and `agentdeploy/__init__.py`.
3. Add a `CHANGELOG.md` entry.
4. Rebuild the Docker image and run the Compose flow once by hand
   ([deployment-docker.md](deployment-docker.md)).
