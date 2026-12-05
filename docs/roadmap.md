# Roadmap

Where AgentDeploy is headed, in rough priority order. This is a plan, not
a promise — but it is the order we would build things in, and the reasons
why.

## Next

**Rolling updates.** Today, changing an agent's image or command means
restarting the deployment (all copies at once). A rolling update would
replace copies one at a time, health-checking each before moving on, and
roll back automatically if the new version never gets healthy.

**A native Kubernetes runtime.** Let the control plane create one pod per
instance through the Kubernetes API, so the same register/deploy/scale API
works on a cluster — complementing the native-workload manifests that ship
today.

**Service discovery endpoint.** `GET /deployments/{id}/endpoints`
returning the live, healthy instance addresses, so agents and gateways can
find each other without scraping instance records.

## After that

**Per-instance log rotation and shipping.** Built-in size-based rotation
for process-runtime logs, and a documented path to forward instance logs to
common log systems.

**Richer health and readiness.** Separate "alive" from "ready," per-agent
health-check intervals and failure thresholds, and a small backoff on
restart loops so a crash-looping agent stops hammering its dependencies.

**OpenTelemetry tracing** for the control plane, and a documented pattern
for propagating trace context into agents.

**A small web UI.** Read-only at first: fleet status, deployment health,
instance logs. The API already exposes everything it needs.

## Longer term

**High availability.** Postgres as an alternative store, plus leader
election so multiple control planes can run behind one address with
exactly one reconciler active.

**Schedules and autoscaling rules.** Time-based replica plans ("3 copies
on weekdays, 1 on weekends") and queue-depth-based autoscaling for worker
agents, declared on the deployment like replicas are today.

**Multi-tenancy.** Teams, per-team API keys, and quotas — for when one
fleet serves several groups.

## Explicit non-goals

- **A workflow/DAG engine.** AgentDeploy runs agents; it does not decide
  the order they call each other in. Use your agent framework for that.
- **A model or prompt registry.** Versioning prompts and models belongs in
  your ML tooling; deployments reference those artifacts, they do not
  manage them.
- **Replacing Kubernetes.** On a cluster, the cluster is the orchestrator.
  AgentDeploy's job there is the registry, the API, and a consistent shape
  for agents — not a second scheduler.
