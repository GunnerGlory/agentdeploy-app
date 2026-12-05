# Troubleshooting

Work from the symptom. Each entry says what is most likely wrong and how to
confirm it. If you are in a hurry: most problems are the agent not keeping
the [contract](agent-contract.md) — wrong port, missing health endpoint, or
a start command that fails.

## A deployment is stuck on `degraded`

**Likely:** some copies are up, some are not passing health checks.

1. `GET /deployments/{id}/health` — how many are healthy vs desired?
2. `GET /deployments/{id}/instances` — find the unhealthy copies.
3. `GET /instances/{id}/logs` — the agent usually says why: a missing env
   var, a dependency it cannot reach, a port it failed to bind.
4. Check the agent honours `PORT` (it must listen on the port the platform
   assigns, not a hardcoded one) and that its health path matches the
   registered `health_path`.

## A deployment is `failed`

**Likely:** nothing could be started at all.

- Process runtime: the `command` is wrong — a path that does not exist, a
  script without execute permission, a missing interpreter. The control
  plane log has the exact error (`start failed: …`). Test the command by
  hand, exactly as registered.
- Docker runtime: the image is not on the host (`docker images`), or the
  name/tag is misspelled. The control plane cannot pull images it cannot
  see — build or pull the image first.

## Instances keep restarting (restart count climbs)

**Likely:** the agent starts, then fails health checks or crashes on a
cycle.

1. Read the instance logs across a restart boundary — crash loops almost
   always print the reason (an exception, an OOM kill, a bad config).
2. Check resources: a container hitting its `memory` limit is killed by
   Docker (`docker inspect` shows `OOMKilled`). Raise the deployment's
   `memory`, or fix the agent's appetite.
3. Check the health endpoint's honesty: an agent that reports healthy
   before its model finishes loading will flap. It should return 200 only
   when ready (see the [contract](agent-contract.md)).

## An instance is `unhealthy` but the agent looks fine

- **Wrong port:** the agent listened on its default instead of `PORT`.
  Curl the instance's health URL yourself:
  `curl localhost:<host_port>/health`.
- **Slow start:** the platform allows a 3-second grace period. An agent
  that needs 30 seconds to boot will flap until it is warm; it recovers on
  its own once a health check lands after startup. If it never recovers,
  make startup faster or split readiness from startup.
- **Health path mismatch:** the agent serves `/healthz` but was registered
  with `/health`. Fix the registration.

## `401` from the API

The API key is set on the server and your client is not sending it (or is
sending a different one). CLI: export `AGENTDEPLOY_API_KEY`. Curl: add
`-H "X-API-Key: $AGENTDEPLOY_API_KEY"`. Remember the control plane reads
the key at startup — if you changed it, restart the control plane.

## `409` when registering an agent

The name is taken. Names are unique on purpose — pick another name, or
delete the existing agent first (only possible once it has no deployments).

## The control plane will not start

- **Port already in use:** something else owns `AGENTDEPLOY_PORT` (8080 by
  default) — often yesterday's control plane. Find it with
  `ss -tlnp | grep 8080` / `lsof -i :8080`.
- **Data directory not writable:** the control plane must create
  `agentdeploy.db` and `logs/` in `AGENTDEPLOY_DATA_DIR`. Check ownership
  and permissions.
- **Docker runtime selected but Docker is down:** startup fails with
  "docker CLI not available or daemon not running." Start Docker, or set
  `AGENTDEPLOY_RUNTIME=process`.

## Instances from a previous run are still alive

Process-runtime instances are independent processes (their own session), so
killing the control plane does **not** kill them — by design, so a control
plane restart is painless. To clean up for real:

- Stop or delete their deployments through the API (preferred), or
- find and kill them: they were started with the agent's command line, and
  their ids/ports are in the instance records and log file names under
  `<data-dir>/logs/`.

Docker-runtime instances: `docker ps --filter name=agentdeploy-` and
`docker rm -f` the ones you no longer want.

## Health checks fail only when the platform makes them

Your manual curl works, but the platform reports unhealthy. Check for a
proxy: the platform deliberately ignores `HTTP_PROXY`/`HTTPS_PROXY` for
health checks (they target `127.0.0.1`), so if your agent is *only*
reachable through a proxy, that is a network design problem, not a bug —
agents must be directly reachable on localhost.

## Something else

Collect these before digging deeper (or asking for help):

```bash
curl localhost:8080/health
curl localhost:8080/metrics
agentdeploy-cli deployments list
# control plane logs (last 15 minutes) and the sick instance's logs
```

The pattern in [Observability](observability.md#debugging-a-sick-deployment-in-order)
solves most mysteries.
