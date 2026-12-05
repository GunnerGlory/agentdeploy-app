# FAQ

**Do I need Docker or Kubernetes to use this?**
No. The process runtime needs only Python 3.11+. Docker and Kubernetes are
options for isolation and scale, not requirements.

**What kinds of agents can run on it?**
Any program, in any language, that keeps four promises: listen on the
`PORT` it is given, answer health checks, stop cleanly on SIGTERM, and log
to stdout. See [The agent contract](agent-contract.md).

**Is an "agent" here an AI agent specifically?**
The platform does not care what the program does. LLM agents, RAG
services, queue workers, scrapers, and cron-style jobs all fit the same
shape. The example agents are an echo responder and a background worker.

**How is this different from just using Docker Compose or Kubernetes?**
Compose starts a fixed set of containers from a file; Kubernetes is a full
cluster platform. AgentDeploy sits in between: a small control plane with
an API for registering agents and declaring "run N copies," self-healing
included, on one host — plus manifests for when you do move to Kubernetes.
If you already run Kubernetes well, run agents as native workloads (see
[deployment-kubernetes.md](deployment-kubernetes.md)).

**What happens when an agent crashes?**
The reconcile loop notices within one interval (5 s by default), marks the
instance exited, and starts a replacement. If the process is alive but
stops answering health checks, it is restarted in place and its restart
count increases.

**What happens when the control plane crashes?**
Instances keep running — they are independent processes/containers. When
the control plane comes back, it re-adopts them and keeps reconciling.
Nothing scales or heals while it is down, so run it under something that
restarts it (Compose `restart: unless-stopped`, systemd, Kubernetes).

**Can two deployments run the same agent?**
Yes — that is the normal pattern for staging vs production, or two
configurations of one agent. Each deployment gets its own instances, env,
and replica count.

**How do I pass configuration or secrets to an agent?**
Configuration: agent `env` and deployment `env`. Secrets: do not put real
secret values in `env` on shared hosts — give the agent a reference and
let it fetch the secret itself. Details in [Security](security.md).

**Where is state kept? Can I back it up?**
One SQLite file plus instance logs, in `AGENTDEPLOY_DATA_DIR`. Copy the
database (hot-copy with `sqlite3 .backup` if the server is running). See
[Operations](operations.md#backups).

**How many agents/instances can it handle?**
Comfortably hundreds of instances per control plane on a small host. The
ceilings you will hit first are host ports, host CPU/RAM for the agents
themselves, and health-check traffic — see
[Operations](operations.md#capacity-rules-of-thumb).

**Can I scale the control plane itself?**
Not in v1: one control plane, one SQLite writer, by design. High
availability (Postgres + leader election) is on the [roadmap](roadmap.md).

**How do agents talk to each other?**
Directly, over HTTP, using each other's host ports (or Service names on
Kubernetes) — the platform is not a message bus. Discover instances through
`GET /deployments/{id}/instances`, or put a gateway/queue of your choice
in front. A built-in service-discovery endpoint is on the roadmap.

**Why does my agent need a health endpoint if it is a background worker?**
Because "the process exists" and "the worker is working" are different
facts. The worker example serves `/health` from a side thread and reports
its tick count — copy that pattern.

**Where do I report bugs or ask for features?**
See [CONTRIBUTING.md](../CONTRIBUTING.md).
