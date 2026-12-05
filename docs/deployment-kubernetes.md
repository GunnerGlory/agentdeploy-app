# Deploying on Kubernetes

## Read this first — the honest scope

Kubernetes already *is* an orchestration platform: Deployments, probes,
and autoscaling are its native language. So on Kubernetes, the sensible
shape is different from a single host:

- **Agents run as native Kubernetes workloads** — one Deployment per agent,
  with replicas, health probes, and resource limits declared in YAML. The
  cluster's own controllers do the reconciling.
- **The AgentDeploy control plane also runs in the cluster** (as a single
  replica with a persistent volume), where it serves as the agent registry
  and API for your tooling and teams.

What the manifests in `k8s/` do **not** do is make the control plane create
pods through its process/Docker runtimes — those runtimes are for
single-host setups. A native Kubernetes runtime for the control plane is on
the [roadmap](roadmap.md). If you need one API that provisions pods today,
drive `kubectl` or the Kubernetes API from your deployment pipeline and use
the manifests below as the template.

This split is deliberate: duplicating Kubernetes' scheduler inside a pod
would give you two systems fighting over the same pods.

## What is in `k8s/`

| File | Contents |
| --- | --- |
| `namespace.yaml` | The `agentdeploy` namespace |
| `control-plane.yaml` | API key Secret, a 1 Gi persistent volume claim, the control plane Deployment (1 replica), and its Service |
| `echo-agent.yaml` | The example agent as a Deployment (2 replicas) + Service + HorizontalPodAutoscaler (2–10 replicas at 70% CPU) |

## Deploy

Build and push the images somewhere your cluster can pull them from, then:

```bash
kubectl apply -f k8s/namespace.yaml
kubectl apply -f k8s/
kubectl -n agentdeploy get pods,svc
kubectl -n agentdeploy port-forward svc/control-plane 8080:8080
curl localhost:8080/health
```

Set the real API key before you expose anything:

```bash
kubectl -n agentdeploy create secret generic agentdeploy-secrets \
  --from-literal=api-key=$(python3 -c "import secrets; print(secrets.token_urlsafe(32))") \
  --dry-run=client -o yaml | kubectl apply -f -
```

(In production, create the Secret from your secret manager instead of
shell history.)

## Running your own agent this way

Copy `echo-agent.yaml` and change four things:

1. `image:` — your agent's image.
2. `containerPort` and the Service port — your agent's port.
3. The probe paths — your agent's health endpoint (see the
   [agent contract](agent-contract.md)).
4. `resources:` — requests and limits sized to your agent.

Then apply it. Scaling is `kubectl -n agentdeploy scale deployment/<name>
--replicas=5`, or let the HPA do it from CPU (or custom) metrics.

## Why the control plane is exactly 1 replica

The store is a single SQLite file on a `ReadWriteOnce` volume, and the
reconcile loop assumes it is the only writer. The Deployment therefore
uses `replicas: 1` with a `Recreate` strategy. Do not scale it up: two
control planes would race. If you need a highly available control plane,
that is the Postgres + leader-election work on the roadmap — until then,
Kubernetes restarting the single pod is the availability story, and it is
a decent one: the pod is stateless apart from the volume, and agent
workloads keep running while it restarts.

## Exposing the API outside the cluster

The Service in `control-plane.yaml` is `ClusterIP` — reachable inside the
cluster and via port-forward only. To expose it, add your own Ingress or
change the Service type, and treat it like any internal admin API:

- TLS in front of it, always.
- `AGENTDEPLOY_API_KEY` set, always.
- Network policy or ingress allow-listing so only your operators and
  tooling can reach it.

See [Security](security.md) for the full checklist.
