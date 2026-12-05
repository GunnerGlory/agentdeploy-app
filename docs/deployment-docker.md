# Deploying with Docker

This is the recommended single-host production setup: the control plane and
every agent instance run in Docker containers, managed by Docker Compose.

## What you get

- The control plane in a container, restarted automatically if it dies
  (`restart: unless-stopped`).
- State (database + logs) in a named volume that survives rebuilds.
- Agent instances as sibling containers on the host, started and stopped by
  the control plane through the Docker socket.
- The two example agent images pre-built, ready to register.

## Before you start

- A Linux host with Docker Engine and the Compose plugin.
- One thing to understand: the control plane mounts
  `/var/run/docker.sock`. Anything that can talk to that socket can control
  Docker on the host — effectively root-level power. That is how the
  platform starts containers, and it is also why you must protect the API
  key and the host. See [Security](security.md).

## Steps

1. **Set the API key.** In the project directory:

   ```bash
   export AGENTDEPLOY_API_KEY=$(python3 -c "import secrets; print(secrets.token_urlsafe(32))")
   ```

   (For a permanent setup, put it in a `.env` file next to
   `docker-compose.yml` instead — Compose reads it automatically.)

2. **Build and start:**

   ```bash
   docker compose up --build -d
   docker compose ps
   curl localhost:8080/health
   ```

3. **Register and deploy an agent.** The example images are already built:

   ```bash
   export AGENTDEPLOY_API_KEY=<the same key>
   alias adcurl='curl -H "X-API-Key: $AGENTDEPLOY_API_KEY"'

   adcurl -X POST localhost:8080/agents -H 'Content-Type: application/json' -d '{
     "name": "echo-agent",
     "image": "agentdeploy/echo-agent:latest",
     "port": 8000
   }'

   adcurl -X POST localhost:8080/deployments -H 'Content-Type: application/json' \
     -d '{"agent_id": "echo-agent", "replicas": 2}'
   ```

   Instances appear as containers named `agentdeploy-inst_<id>`:

   ```bash
   docker ps --filter name=agentdeploy-
   ```

4. **Use your own agents** by building their images on the host (the
   control plane can only start images the host's Docker already has) and
   registering them by image name, exactly as above.

## Day-to-day commands

```bash
docker compose logs -f control-plane   # control plane logs (JSON lines)
docker compose restart control-plane   # restart only the control plane
docker compose down                    # stop the platform (instances keep
                                       # running unless you stop their
                                       # deployments first)
docker compose up --build -d           # upgrade: rebuild and restart
```

To stop agent instances as well, stop or delete their deployments through
the API *before* `docker compose down`, or clean up afterwards with
`docker rm -f $(docker ps -aq --filter name=agentdeploy-inst_)`.

## Resource limits

Set `cpu` and `memory` on a deployment to cap each instance:

```bash
adcurl -X POST localhost:8080/deployments -H 'Content-Type: application/json' \
  -d '{"agent_id": "echo-agent", "replicas": 2, "cpu": "0.5", "memory": "512m"}'
```

These map to Docker's `--cpus` and `--memory`. The process runtime ignores
them (a subprocess has no built-in limits); on a process-runtime host, use
systemd or cgroups if you need hard caps.

## Data and backups

Everything that matters is in the `agentdeploy-data` volume (mounted at
`/data` in the container): the SQLite database and, for the process
runtime, instance logs. Back it up by copying the database file while the
control plane is stopped, or with `sqlite3 .backup`. See
[Operations](operations.md#backups).

## Troubleshooting this setup

- **`docker version` errors inside the control plane logs** — the socket
  mount is missing or the host's Docker daemon is down.
- **Instances start then vanish** — check `docker logs agentdeploy-inst_<id>`
  and the instance logs endpoint; usually the agent is not honouring the
  [contract](agent-contract.md) (wrong port, no health endpoint).
- **Port conflicts on the host** — instance host ports start at
  `AGENTDEPLOY_BASE_PORT` (9000). Change it in the Compose `environment:`
  block if that range is taken.
- More in [Troubleshooting](troubleshooting.md).
