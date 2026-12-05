# Getting started

This guide takes you from a fresh checkout to a running multi-agent
deployment in about five minutes, using the example agents that ship with
the project. Everything here uses the **process runtime**, which needs
nothing but Python — no Docker, no cloud account.

## 1. Install

```bash
git clone <your-copy-of-this-repo> agentdeploy-app
cd agentdeploy-app
make install
```

That creates a virtual environment in `.venv/` and installs the four
runtime dependencies (FastAPI, Uvicorn, Pydantic, httpx) plus pytest.

## 2. Start the control plane

```bash
make run
```

You should see a warning that `AGENTDEPLOY_API_KEY` is not set (fine for
this walkthrough — see [Security](security.md) before real use) and a line
saying the server is listening on port 8080.

Check it is alive:

```bash
curl localhost:8080/health
# {"status":"ok","version":"1.0.0","deployments":0}
```

## 3. Run the demo

In a second terminal:

```bash
make demo
```

The demo starts its **own** throwaway control plane on a scratch port, so
it does not disturb the one you just started. It will:

1. Register the example **echo agent**.
2. Deploy **two copies** of it.
3. Wait until both copies report healthy.
4. Send a message to one copy and show the reply.
5. Read the copy's logs through the API.
6. Scale down to one copy, then stop the deployment.

If the demo prints `Demo OK`, the whole loop works on your machine.

## 4. Do it yourself, step by step

Now use the control plane you started in step 2.

**Register the echo agent.** An agent is just a program plus a short
description of how to run it:

```bash
curl -X POST localhost:8080/agents -H 'Content-Type: application/json' -d '{
  "name": "echo-agent",
  "description": "Replies to messages by echoing them",
  "command": ["python3", "examples/agents/echo_agent/agent.py"],
  "port": 8000
}'
```

The response includes an `id` like `agent_ab12cd34ef56`. (You can also use
the name, `echo-agent`, anywhere an agent id is expected.)

**Deploy two copies:**

```bash
curl -X POST localhost:8080/deployments -H 'Content-Type: application/json' \
  -d '{"agent_id": "echo-agent", "replicas": 2}'
```

The response lists the deployment and its two instances, each with a
`host_port` — the port on your machine that reaches that copy.

**Call an instance.** Use one of the `host_port` values from the response:

```bash
curl -X POST localhost:19000/invoke -H 'Content-Type: application/json' \
  -d '{"message": "hello"}'
# {"agent":"echo-agent","instance":"inst_...","reply":"Echo: hello"}
```

**Check health:**

```bash
curl localhost:8080/deployments/<deployment-id>/health
# {"deployment_id":"...","desired":2,"running":2,"healthy":2,"status":"running"}
```

**Scale and stop:**

```bash
curl -X POST localhost:8080/deployments/<deployment-id>/scale \
  -H 'Content-Type: application/json' -d '{"replicas": 3}'
curl -X POST localhost:8080/deployments/<deployment-id>/stop
```

## 5. Use the CLI instead of curl

The same operations, with less typing:

```bash
export AGENTDEPLOY_URL=http://localhost:8080
.venv/bin/agentdeploy-cli agents list
.venv/bin/agentdeploy-cli deploy echo-agent --replicas 2
.venv/bin/agentdeploy-cli deployments list
.venv/bin/agentdeploy-cli logs <instance-id>
```

## Where to go next

- Run **your own** agent: read [The agent contract](agent-contract.md) —
  it is short, and the echo agent is a complete working example.
- Run it **for real**, with containers: [Deploying with Docker](deployment-docker.md).
- Understand **how it works**: [Concepts](concepts.md) and
  [Architecture](architecture.md).
- Turn on **authentication** before exposing it anywhere: [Security](security.md).
