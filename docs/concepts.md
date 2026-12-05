# Concepts

AgentDeploy is built on four ideas. Once these make sense, everything else
in the system — the API, the screens, the logs — falls into place.

## 1. Agent

An **agent** is a program that does a job: answers questions, processes a
queue, watches a data feed. In AgentDeploy, "agent" also means the
*registration* of that program: its name, how to start it, which port it
listens on, and what environment variables it needs.

Registering an agent does not run anything. It just writes down, once, what
the program is — so nobody has to remember the right command line ever
again.

An agent is started one of two ways, depending on the runtime:

- a **command** (for the process runtime), like
  `python3 examples/agents/echo_agent/agent.py`
- a **container image** (for the Docker runtime), like
  `agentdeploy/echo-agent:latest`

## 2. Deployment

A **deployment** is a statement of intent: *"run this agent, this many
copies, with these settings."*

```
deployment:  echo-agent, 3 copies, env MODE=fast
```

You create a deployment once, and you can change it later — most importantly
the number of copies (**replicas**). Deployments also carry per-deployment
environment variables, which override the agent's own, and optional CPU and
memory limits (used by the Docker runtime).

A deployment has a status that always tells the truth about right now:

| Status | Meaning |
| --- | --- |
| `pending` | Known about, not yet started |
| `running` | All copies are up and healthy |
| `degraded` | Some copies are missing or unhealthy — the platform is working on it |
| `stopped` | You stopped it; it stays stopped until you scale or restart it |
| `failed` | Nothing could be started at all (for example, a bad command) |

## 3. Instance

An **instance** is one running copy of an agent, created by a deployment.
If a deployment asks for 3 replicas, it has 3 instances.

Each instance has:

- an **index** (0, 1, 2, …) so copies can tell themselves apart,
- a **host port** — the port on the host machine that reaches this copy,
- a **handle** — its process id (process runtime) or container id (Docker),
- a **health state** — whether it is currently answering its health check,
- a **restart count** — how many times the platform has restarted it.

Instances are disposable. If one dies, the platform starts another. Any
state that matters must live outside the instance (in a database, a queue,
or a shared file store) — see the [agent contract](agent-contract.md).

## 4. The reconcile loop

The **reconciler** is the part of the platform that is always asking one
question: *"Does reality match what the user asked for?"*

Every few seconds (and immediately whenever you change something) it:

1. Reads every deployment: how many copies *should* exist.
2. Looks at the instances: how many *do* exist, whether their processes are
   alive, and whether they answer health checks.
3. Fixes any difference:
   - too few copies → start more,
   - too many copies → stop the extras,
   - a copy is dead → replace it,
   - a copy is alive but not answering health checks → restart it.

This is why the platform heals itself. You never write "restart the agent"
logic; you declare the end state you want, and the loop keeps making it
true. It is the same idea that powers Kubernetes, in a much smaller box.

## How the pieces relate

```
Agent (registered once)
   │
   ├─ Deployment A: 3 copies ── Instance 0, Instance 1, Instance 2
   └─ Deployment B: 1 copy  ── Instance 0     (different settings, same agent)

Reconcile loop: watches all deployments, all the time.
```

One agent can have several deployments — for example a `staging` deployment
with one copy and a `production` deployment with five, using different
environment variables.

## The two runtimes

A **runtime** is how instances actually get started:

| Runtime | Instances are… | Good for |
| --- | --- | --- |
| `process` | Local subprocesses on the host | Development, single-host production, simple setups |
| `docker` | Docker containers | Isolation between agents, reproducible environments, busier hosts |

You pick one per control plane, with the `AGENTDEPLOY_RUNTIME` setting. The
rest of the system — API, deployments, health, logs — works the same either
way. On Kubernetes, the cluster itself plays this role; see
[Deploying on Kubernetes](deployment-kubernetes.md).
