# Configuration

Every setting is an environment variable with the `AGENTDEPLOY_` prefix.
Copy `.env.example` to `.env`, adjust it, and export the values (or set them
in your Compose file, systemd unit, or Kubernetes manifests). There are no
config files to learn and no settings hidden anywhere else.

## All settings

| Variable | Default | What it does |
| --- | --- | --- |
| `AGENTDEPLOY_DATA_DIR` | `./data` | Where the database and instance logs live. Point this at durable storage in production. |
| `AGENTDEPLOY_RUNTIME` | `process` | How instances are started: `process` (local subprocesses) or `docker` (containers). See [Concepts](concepts.md#the-two-runtimes). |
| `AGENTDEPLOY_API_KEY` | *(empty)* | If set, every API request must send it as the `X-API-Key` header. If empty, **auth is off** — a warning is logged at startup. Set it anywhere beyond your laptop. |
| `AGENTDEPLOY_PORT` | `8080` | Port the control plane API listens on. |
| `AGENTDEPLOY_BASE_PORT` | `9000` | First host port handed out to instances. Each instance gets the next free port at or above this. Make sure the range is free on the host and allowed by your firewall if instances must be reachable. |
| `AGENTDEPLOY_RECONCILE_INTERVAL` | `5` (seconds) | How often the reconcile loop checks that reality matches intent. Lower = faster self-healing, slightly more CPU and health-check traffic. `0` disables the loop (the API still reconciles on every change and health query); used by tests. |
| `AGENTDEPLOY_LOG_FORMAT` | `json` | Control plane log format: `json` (one object per line, for log systems) or `text` (for humans at a terminal). |

## Settings that are per-agent or per-deployment

These are not environment variables; they travel with the records
themselves (see the [API reference](api-reference.md)):

- **Agent:** `port`, `health_path`, `env`, plus `command` or `image`.
- **Deployment:** `replicas`, `env` (overrides agent env key-by-key),
  `cpu`, `memory` (Docker runtime only).

## How environment variables reach an instance

When an instance starts, its environment is built in this order — later
wins:

1. The host's environment (process runtime) or the image's environment
   (Docker runtime).
2. The agent's registered `env`.
3. The deployment's `env`.
4. Platform variables: `PORT`, `AGENT_NAME`, `AGENT_ID`, `DEPLOYMENT_ID`,
   `INSTANCE_ID`, `INSTANCE_INDEX`. These always win, so agents cannot
   accidentally override their own identity.

## Sensible production values

```bash
AGENTDEPLOY_DATA_DIR=/var/lib/agentdeploy
AGENTDEPLOY_RUNTIME=docker
AGENTDEPLOY_API_KEY=<a long random string>
AGENTDEPLOY_PORT=8080
AGENTDEPLOY_BASE_PORT=9000
AGENTDEPLOY_RECONCILE_INTERVAL=5
AGENTDEPLOY_LOG_FORMAT=json
```

Generate an API key with:

```bash
python3 -c "import secrets; print(secrets.token_urlsafe(32))"
```

## Changing settings

Settings are read once, at startup. To change them, restart the control
plane — running instances are not disturbed by a control plane restart;
the loop re-adopts them when it comes back (see
[Architecture](architecture.md#failure-modes-honestly)).
