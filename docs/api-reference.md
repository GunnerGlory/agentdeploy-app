# API reference

The control plane is a REST API. Everything the CLI does, the API does;
anything that talks HTTP can drive the platform.

- **Base URL:** `http://<host>:8080` by default (see `AGENTDEPLOY_PORT`).
- **Auth:** if `AGENTDEPLOY_API_KEY` is set, send it on every request as
  `X-API-Key: <key>`. Only `GET /` and `GET /health` are exempt.
- **Format:** JSON in, JSON out. Errors are `{"detail": "..."}` with a
  matching HTTP status code.
- **Interactive docs:** open `/docs` on a running server for the live
  OpenAPI explorer — it is generated from the same code that serves these
  endpoints, so it can never drift out of date.

## System

### `GET /`

Name and version of the server.

```json
{"name": "agentdeploy", "version": "1.0.0", "api_docs": "/docs"}
```

### `GET /health`

Liveness probe for the control plane itself. Exempt from auth so load
balancers and container health checks can use it.

```json
{"status": "ok", "version": "1.0.0", "deployments": 3}
```

### `GET /metrics`

Plain-text counters in Prometheus format: deployments by status, running
instances, healthy instances. See [Observability](observability.md).

## Agents

### `POST /agents` — register an agent

| Field | Type | Required | Notes |
| --- | --- | --- | --- |
| `name` | string | yes | Unique. Letters, digits, `-`, `_`; spaces become `-` |
| `description` | string | no | For humans |
| `image` | string | docker runtime | Container image, e.g. `my-agent:latest` |
| `command` | string[] | process runtime | Command line, e.g. `["python3", "agent.py"]` |
| `port` | int | no (default 8000) | Port the agent listens on inside its runtime |
| `health_path` | string | no (default `/health`) | Path polled for health checks |
| `env` | object | no | Environment variables for every instance |

Returns `201` with the full agent, including its `id`. Returns `409` if the
name is taken.

```bash
curl -X POST localhost:8080/agents -H 'Content-Type: application/json' -d '{
  "name": "echo-agent",
  "command": ["python3", "examples/agents/echo_agent/agent.py"],
  "port": 8000
}'
```

### `GET /agents` — list agents

Returns an array of all registered agents.

### `GET /agents/{id}` — get one agent

Accepts the agent `id` **or** its `name`. `404` if unknown.

### `DELETE /agents/{id}` — remove an agent

Returns `204`. Returns `409` while the agent still has deployments — delete
those first, so nothing is ever deleted out from under a running workload.

## Deployments

### `POST /deployments` — create a deployment

| Field | Type | Required | Notes |
| --- | --- | --- | --- |
| `agent_id` | string | yes | Agent `id` or `name` |
| `replicas` | int | no (default 1) | 0–50 copies |
| `env` | object | no | Overrides the agent's env for this deployment |
| `cpu` | string | no | CPU limit, Docker runtime (e.g. `"500m"` style values are passed to Docker as `--cpus`; use decimal CPUs like `"0.5"`) |
| `memory` | string | no | Memory limit, Docker runtime (e.g. `"512m"`) |

The deployment is reconciled immediately — instances start before the
response returns (they may still be in their startup grace period). Returns
`201` with a `DeploymentDetail`:

```json
{
  "deployment": {
    "id": "dep_ab12cd34ef56",
    "agent_id": "agent_...",
    "replicas": 2,
    "status": "degraded",
    "created_at": "…", "updated_at": "…"
  },
  "instances": [
    {"id": "inst_...", "index": 0, "status": "starting",
     "host_port": 9000, "healthy": false, "restarts": 0}
  ]
}
```

`degraded` right after creation is normal: it means "copies exist but have
not passed a health check yet." Poll `GET /deployments/{id}/health` until
it reports `running`.

### `GET /deployments` — list deployments

Array of deployment records (without instances).

### `GET /deployments/{id}` — get one deployment

A `DeploymentDetail`: the deployment plus all its instances, including
stopped and exited ones, so you can see what happened.

### `POST /deployments/{id}/scale`

Body: `{"replicas": 3}`. Changes the desired copy count and reconciles
immediately. Scaling to `0` stops all copies and marks the deployment
`stopped`; scaling back up revives it.

### `POST /deployments/{id}/stop`

Stops all copies and marks the deployment `stopped`. A stopped deployment
is left alone by the reconcile loop until you scale or restart it.

### `POST /deployments/{id}/restart`

Stops all copies, throws away the instance records, and starts fresh
copies. Use it after changing an agent's env or when copies are stuck.

### `DELETE /deployments/{id}`

Stops everything and removes the deployment and its instance records.
Returns `204`. The agent registration remains.

### `GET /deployments/{id}/health`

Triggers a reconcile, then reports the truth:

```json
{"deployment_id": "dep_...", "desired": 2, "running": 2,
 "healthy": 2, "status": "running"}
```

### `GET /deployments/{id}/instances`

Array of the deployment's instance records.

## Instances

### `GET /instances/{id}/logs?tail=100`

The captured stdout+stderr of one instance. `tail` is the number of lines
from the end (1–5000, default 100).

```json
{"instance_id": "inst_...", "logs": "echo-agent instance inst_... listening on port 9000\n…"}
```

For the process runtime these come from the instance's log file; for Docker
they come from `docker logs`.

## Status codes you will actually see

| Code | Means |
| --- | --- |
| `200` | Fine |
| `201` | Created (agent or deployment) |
| `204` | Deleted; nothing to return |
| `401` | Missing or wrong `X-API-Key` |
| `404` | No such agent / deployment / instance |
| `409` | Conflict: duplicate agent name, or deleting an agent that still has deployments |
| `422` | The request body failed validation; `detail` says which field |
