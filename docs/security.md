# Security

AgentDeploy can start programs on your machines. That is its job — and it
means the control plane deserves the same care you would give any admin
tool. This page is the honest list of what to lock down.

## The big three

### 1. Set the API key

Without `AGENTDEPLOY_API_KEY`, **anyone who can reach the API can register
and run arbitrary commands** on the host (process runtime) or start
arbitrary containers (Docker runtime). That is by design for local
development and unacceptable anywhere else.

```bash
AGENTDEPLOY_API_KEY=$(python3 -c "import secrets; print(secrets.token_urlsafe(32))")
```

- Clients send it as the `X-API-Key` header.
- The key is compared in constant time; wrong keys get `401`.
- Rotate it by changing the variable and restarting the control plane
  (instances are not disturbed).
- Treat the key like a password: secret manager or `.env` file with tight
  permissions, never in git.

### 2. Do not expose the API to the open internet

The API is an operations tool, not a public service. Run it on a private
network, behind a VPN or bastion, or bound to localhost with an SSH tunnel
or reverse proxy in front. If a proxy fronts it, terminate TLS there —
the API itself serves plain HTTP. The Kubernetes Service ships as
`ClusterIP` for the same reason.

### 3. Respect the Docker socket

In the Docker/Compose setup, the control plane mounts the host's Docker
socket. That is **root-equivalent power over the host** — necessary for
the platform to start containers, and the reason rules 1 and 2 are not
optional in that mode. If your threat model forbids it, use the process
runtime with a dedicated unprivileged user instead, or Kubernetes, where
agents run as ordinary pods with the permissions you grant them.

## Running the control plane with least privilege

- **Process runtime:** run the control plane as a dedicated user
  (e.g. `agentdeploy`) that owns the data directory and nothing else.
  Agents run as that same user — if you need stronger separation between
  agents, use the Docker runtime or Kubernetes.
- **Docker runtime:** agents are containers; still give each deployment
  `cpu`/`memory` limits so one runaway agent cannot starve the host.
- **Kubernetes:** the manifests run agents as ordinary Deployments. Add
  `securityContext` (non-root user, read-only root filesystem, dropped
  capabilities) to your own agents' manifests, and a NetworkPolicy if your
  agents should not talk to each other.

## Secrets for agents

Agents get configuration through environment variables (agent `env` +
deployment `env`). Be aware:

- Env values are stored in the platform's database and are visible in the
  process list (`ps e`) and in `docker inspect`. **Do not put real secrets
  (API keys, passwords, tokens) in agent env on a shared host.**
- Prefer giving agents a *reference* (a path, a secret name, a role) and
  letting them fetch the secret from your secret manager at startup, using
  the host's or cloud's identity.
- Instance log files may contain whatever agents print. If an agent logs
  secrets, that is an agent bug — fix the agent, and treat the log
  directory as sensitive.

## Data at rest

- The database (`agentdeploy.db`) contains registrations, deployments, and
  env values — protect it like a config file: owner-only permissions,
  encrypted disk/volume in production, backups handled the same way.
- Backups of the database are backups of everything above. Store them
  where you store secrets.

## Network notes

- Instance host ports (`AGENTDEPLOY_BASE_PORT` upward) listen on all
  interfaces in the process runtime. If instances should only be reachable
  locally or through a gateway, firewall that range accordingly.
- Agent health checks are plain HTTP GETs from the control plane to
  `127.0.0.1`. Health endpoints should never perform actions or return
  sensitive data — they are unauthenticated by design.

## Checklist

- [ ] `AGENTDEPLOY_API_KEY` set to a long random value, stored in a secret
      manager or protected `.env`
- [ ] API reachable only from operator networks / VPN / localhost
- [ ] TLS in front of the API if it crosses any network you do not control
- [ ] Control plane runs as a dedicated user (process runtime) or with the
      socket risk accepted and documented (Docker runtime)
- [ ] No real secrets in agent/deployment `env`; agents fetch secrets by
      reference
- [ ] Deployment `cpu`/`memory` limits set for untrusted or hungry agents
- [ ] Data directory permissions owner-only; backups encrypted
- [ ] Instance port range firewalled to match your intended exposure
