# Operations

The day-2 guide: what you actually do once the platform is running.

## The daily picture

Three commands tell you almost everything:

```bash
curl localhost:8080/health                       # is the control plane up?
curl localhost:8080/metrics                      # how many of what, right now
agentdeploy-cli deployments list                 # statuses at a glance
```

A healthy fleet: every deployment `running`, `healthy == desired` in each
deployment's health report, instance restart counts low and stable.

## Scaling

Change `replicas` and the platform converges:

```bash
agentdeploy-cli deployments scale <deployment-id> 5
```

- **Scale up** when queues grow or response times sag. New copies pass
  health checks within seconds.
- **Scale down** stops the highest-index copies first. Copies get SIGTERM
  and a few seconds to finish in-flight work (see the
  [agent contract](agent-contract.md)) — chatty agents should drain on
  SIGTERM, not when killed.
- **Scale to 0** parks a deployment: no copies run, the record remains, and
  scaling back up revives it.

## Rolling out a new agent version

There is no built-in rolling updater yet (it is on the [roadmap](roadmap.md)),
so rollouts are a short manual dance:

**Docker runtime**

1. Build and tag the new image (`my-agent:v2`).
2. Register it as a *new* agent name (`my-agent-v2`) or re-register the
   image under the same name **after** step 3 — registrations are looked
   up when instances start.
3. Restart the deployment: `POST /deployments/{id}/restart`. Copies come
   back on the new image. Watch the health endpoint until `running`.
4. For a gentler rollout, create a second deployment of the new version,
   shift traffic, then delete the old one.

**Process runtime**

1. Deploy the new code where the registered `command` points (or register
   the new path as a new agent).
2. Restart the deployment as above.

Either way: if the new version fails health checks, the deployment shows
`degraded` and restart counts climb — that is your signal to roll back by
restarting with the previous image/command.

## Restarts

- **One sick copy:** do nothing — the loop restarts unhealthy copies and
  replaces dead ones automatically.
- **All copies stuck** (bad config, poisoned cache): fix the cause, then
  `POST /deployments/{id}/restart` for a clean slate.
- **The control plane itself:** restart the process/container freely.
  Instances keep running; the loop re-adopts them. Verify afterwards with
  `/health` and one deployment health report.

## Reading logs

```bash
agentdeploy-cli logs <instance-id> --tail 200
curl "localhost:8080/instances/<instance-id>/logs?tail=200"
docker logs agentdeploy-inst_<id>        # docker runtime, on the host
docker compose logs -f control-plane     # the platform's own logs
```

Control plane logs are JSON lines with `agent_id`, `deployment_id`, and
`instance_id` fields where relevant — filter on those in your log system.
Instance logs for the process runtime live in `<data-dir>/logs/`; they are
**not rotated** — put `logrotate` or a log shipper on that directory, or
instances with a lot to say will eventually fill the disk.

## Backups

Everything that matters is the data directory:

- `agentdeploy.db` — agents, deployments, instances.
- `logs/` — instance logs (nice to have, not precious).

**Backup:** stop the control plane (or use `sqlite3 agentdeploy.db
".backup backup.db"` for a hot copy) and copy the database somewhere safe.
**Restore:** put the database back, start the control plane, and let the
reconcile loop sort reality out: it will restart whatever should be
running.

The Docker volume (`agentdeploy-data`) and the Kubernetes PVC hold the
same files in those setups.

## Upgrades

1. Back up the database (above).
2. `git pull`, `make install` (or rebuild the image:
   `docker compose up --build -d`).
3. Restart the control plane. There are no migrations in v1 — the store
   creates tables if missing and reads older records as-is.
4. Check `/health`, then one deployment's health report, then the logs of
   one instance per deployment.

## Capacity rules of thumb

- One control plane comfortably manages **hundreds of instances** on a
  small host; the reconcile loop is a few database reads and health checks
  per instance every few seconds.
- Health-check traffic scales with instances × (1 / interval). At 500
  instances and a 5-second interval, that is 100 small requests/second —
  spread across your agents, trivial for them, noticeable for the control
  plane. Raise the interval if it ever matters.
- Host ports are a finite range: instances take one port each from
  `AGENTDEPLOY_BASE_PORT` upward. Plan the range and the firewall together.

## Housekeeping

- Delete deployments you no longer need; their instance records and logs
  linger otherwise.
- Watch for agents whose restart counts only ever climb — that is a sick
  agent, not a platform problem. Fix the agent.
- Review registered agents quarterly; delete ones nothing deploys anymore.
