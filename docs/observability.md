# Observability

How to see what the platform and your agents are doing — and how to notice
trouble before your users do.

## The three signals

### 1. Health (is it working right now?)

- `GET /health` — the control plane itself. Point your load balancer,
  container health check, or uptime monitor here. It is exempt from API
  auth for exactly this reason.
- `GET /deployments/{id}/health` — per deployment: desired, running, and
  healthy copy counts plus the status. This is the single most useful
  "should I worry?" call in the system.
- Instance records (`GET /deployments/{id}/instances`) carry `healthy`,
  `last_health_at`, and `restarts` per copy.

### 2. Metrics (how is it trending?)

`GET /metrics` returns Prometheus-format counters:

```
agentdeploy_deployments{status="running"} 4
agentdeploy_deployments{status="degraded"} 1
agentdeploy_instances_running 11
agentdeploy_instances_healthy 10
```

Scrape it with Prometheus, or just eyeball it with curl. The two numbers to
watch: deployments in `degraded`/`failed`, and the gap between
`instances_running` and `instances_healthy`.

### 3. Logs (what happened?)

- **Control plane logs** go to stdout as JSON lines (or text, per
  `AGENTDEPLOY_LOG_FORMAT`):

  ```json
  {"ts": "2026-10-03T12:00:01+00:00", "level": "INFO", "logger": "agentdeploy.orchestrator", "msg": "instance exited", "instance_id": "inst_…"}
  ```

  Records carry `agent_id` / `deployment_id` / `instance_id` fields when
  they are about a specific thing — filter on them.
- **Instance logs** are the agent's own stdout/stderr, fetched per instance
  through `GET /instances/{id}/logs` or `agentdeploy-cli logs <id>`. In the
  Docker runtime they are also in `docker logs`.

Ship both to your log system of choice (the control plane writes to stdout
precisely so Docker/systemd/journald can collect it with no extra setup).

## What to alert on

Start with these four; tune the thresholds to your fleet:

| Alert | Condition | Means |
| --- | --- | --- |
| Deployment degraded | any deployment `degraded` or `failed` for > 5 minutes | The platform cannot heal something on its own — usually a bad agent build or config |
| Restart storm | one instance's `restarts` up by > 5 in 10 minutes | A sick agent crash-looping; check its logs |
| Control plane down | `/health` failing for > 1 minute | Nothing heals or scales until it is back (instances keep running) |
| Healthy gap | `instances_healthy` < 90% of `instances_running` for > 10 minutes | Slow-burning trouble: resource pressure, a bad dependency, a hanging agent |

## Debugging a sick deployment, in order

1. `GET /deployments/{id}/health` — how many copies are actually healthy?
2. `GET /deployments/{id}/instances` — which copies are unhealthy, and
   what are their restart counts?
3. `GET /instances/{id}/logs` for the worst copy — agents almost always
   say what is wrong in their last log lines.
4. Control plane logs filtered by that `deployment_id` — start failures
   and restart decisions are recorded there.
5. Still stuck? [Troubleshooting](troubleshooting.md).

## Tracing a single request

There is no built-in distributed tracing in v1. The pragmatic pattern:
have agents log `INSTANCE_ID` (it is in their environment) plus a
correlation id from the incoming request, and grep across instance logs.
OpenTelemetry instrumentation for the control plane is on the
[roadmap](roadmap.md).
