# AgentDeploy

A platform for deploying and running **multi-agent systems** in production.

You register your agents once, then tell AgentDeploy how many copies of each
one to run. AgentDeploy starts them, watches their health, restarts them when
they break, scales them up or down on request, and shows you their logs —
through a REST API, a command-line tool, or interactive API docs.

![status](https://img.shields.io/badge/status-v1.0-green) ![python](https://img.shields.io/badge/python-3.11%2B-blue)

## Why this exists

Running one agent on your laptop is easy. Running twenty agents, on a
server, all day, is a different job:

- One crashes at 3 a.m. and nobody notices until morning.
- You need three copies of the busy one and one copy of the quiet one.
- You changed a setting and now you are not sure which copies picked it up.
- The logs are scattered across five terminal windows.

AgentDeploy is the boring, reliable layer that handles that job, so your
agents themselves can stay small and focused.

## Quick start

You need Python 3.11 or newer. Docker is optional (it unlocks the container
runtime; the built-in process runtime needs nothing extra).

```bash
make install        # create .venv and install dependencies
make run            # start the control plane on http://localhost:8080
```

In a second terminal, run the end-to-end demo — it registers the example
echo agent, deploys two copies, calls one, scales down, and stops:

```bash
make demo
```

Or drive it yourself with curl:

```bash
# Register an agent (a program the platform can run)
curl -X POST localhost:8080/agents -H 'Content-Type: application/json' -d '{
  "name": "echo-agent",
  "command": ["python3", "examples/agents/echo_agent/agent.py"],
  "port": 8000
}'

# Deploy two copies of it
curl -X POST localhost:8080/deployments -H 'Content-Type: application/json' \
  -d '{"agent_id": "echo-agent", "replicas": 2}'

# Check health, read logs, scale, stop — see docs/api-reference.md
```

Interactive API documentation is built in: open
[http://localhost:8080/docs](http://localhost:8080/docs) while it runs.

## What you get

- **Agent registry** — every agent your team runs, described once.
- **Deployments with replicas** — say how many copies; the platform keeps
  that many healthy copies running.
- **Self-healing** — crashed or unhealthy instances are restarted or
  replaced automatically.
- **Health checks** — every instance is polled on its health endpoint.
- **Logs in one place** — per-instance logs through the API or CLI.
- **Two runtimes** — local processes (simple, single host) or Docker
  containers (isolated). Kubernetes manifests are included for running the
  platform and agents as native cluster workloads.
- **API-key authentication**, structured JSON logs, and a `/metrics`
  endpoint for monitoring.
- **A CLI** (`agentdeploy-cli`) for the common day-to-day commands.

## Documentation

Start with [Getting started](docs/getting-started.md), then read the rest as
you need it:

| Guide | What it covers |
| --- | --- |
| [Concepts](docs/concepts.md) | The four ideas the whole system is built on |
| [Architecture](docs/architecture.md) | How the parts fit together, and why |
| [The agent contract](docs/agent-contract.md) | What an agent must do to run on the platform |
| [API reference](docs/api-reference.md) | Every endpoint, with examples |
| [Configuration](docs/configuration.md) | Every setting, in plain language |
| [Deploying with Docker](docs/deployment-docker.md) | The Docker Compose setup |
| [Deploying on Kubernetes](docs/deployment-kubernetes.md) | The Kubernetes setup, honestly scoped |
| [Operations](docs/operations.md) | Day-2 work: scaling, upgrades, backups |
| [Observability](docs/observability.md) | Logs, health, metrics, alerting |
| [Security](docs/security.md) | Keys, secrets, and hardening |
| [Troubleshooting](docs/troubleshooting.md) | When something is wrong |
| [Development](docs/development.md) | Working on AgentDeploy itself |
| [FAQ](docs/faq.md) | Short answers to common questions |
| [Roadmap](docs/roadmap.md) | Where this goes next |

## Project layout

```
agentdeploy/     the control plane (API, orchestrator, runtimes, store, CLI)
examples/        two example agents to learn from and copy
k8s/             Kubernetes manifests
tests/           the test suite (pytest)
scripts/demo.py  end-to-end demo / smoke test
docs/            the guides linked above
```

## License

MIT. See [CHANGELOG.md](CHANGELOG.md) for release history and
[CONTRIBUTING.md](CONTRIBUTING.md) if you want to help.
