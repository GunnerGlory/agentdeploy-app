# Changelog

All notable changes to AgentDeploy are recorded here. The format follows
[Keep a Changelog](https://keepachangelog.com/), and versions follow
semantic versioning.

## [1.0.0] — 2026-10-03

First release.

### Added

- **Control plane API** (FastAPI): agent registry, deployments with
  replicas, scale / stop / restart / delete, per-deployment health reports,
  per-instance logs, `/health` probe, and a Prometheus-format `/metrics`
  endpoint. Interactive OpenAPI docs at `/docs`.
- **Orchestrator** with a reconcile loop: desired state vs reality,
  automatic replacement of dead instances, in-place restart of unhealthy
  ones, a 3-second startup grace period, and restart counting.
- **Two runtimes:** process (local subprocesses, per-instance log files)
  and Docker (one container per instance, CPU/memory limits from the
  deployment).
- **Storage:** SQLite (WAL) behind a single `Store` class; state is one
  database file plus a logs directory.
- **Authentication:** optional `X-API-Key` header auth (constant-time
  comparison), off by default with a startup warning for local development.
- **CLI** (`agentdeploy-cli`) covering agents, deployments, deploy, scale,
  stop, and logs.
- **Example agents:** an echo agent and a background worker agent, both
  standard-library-only, each with a Dockerfile.
- **Packaging:** control-plane `Dockerfile`, a Docker Compose stack
  (control plane + pre-built example images), and Kubernetes manifests
  (control plane, example agent with HPA).
- **Demo:** `scripts/demo.py` / `make demo` — a full
  register → deploy → healthy → call → logs → scale → stop run against a
  throwaway server.
- **Tests:** pytest suite exercising the store, the orchestrator against
  real subprocesses (including crash replacement), and the API end to end
  (including auth).
- **Documentation:** a full plain-language guide set in `docs/` —
  concepts, architecture, agent contract, API reference, configuration,
  Docker and Kubernetes deployment, operations, observability, security,
  troubleshooting, development, FAQ, and roadmap.
