#!/usr/bin/env python3
"""End-to-end demo / smoke test.

Starts a real control plane on a scratch port with a temp data directory,
registers the example echo agent, deploys two copies, waits for them to
become healthy, calls one, scales down, and stops. Prints each step.

    .venv/bin/python scripts/demo.py
"""
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parent.parent
PORT = 18099
BASE = f"http://127.0.0.1:{PORT}"


def wait_for(predicate, description, timeout=30):
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            if predicate():
                return
        except Exception:
            pass  # not up yet; keep waiting
        time.sleep(0.5)
    raise SystemExit(f"timed out waiting for: {description}")


def main():
    env = {
        **os.environ,
        "AGENTDEPLOY_DATA_DIR": tempfile.mkdtemp(prefix="agentdeploy-demo-"),
        "AGENTDEPLOY_RUNTIME": "process",
        "AGENTDEPLOY_PORT": str(PORT),
        "AGENTDEPLOY_BASE_PORT": "19000",
        "AGENTDEPLOY_RECONCILE_INTERVAL": "1",
        "AGENTDEPLOY_API_KEY": "",
        "AGENTDEPLOY_LOG_FORMAT": "text",
    }
    server = subprocess.Popen(
        [sys.executable, "-m", "agentdeploy"], cwd=ROOT, env=env,
        stdout=subprocess.DEVNULL, stderr=subprocess.STDOUT,
    )
    try:
        with httpx.Client(base_url=BASE, timeout=10, trust_env=False) as client:
            wait_for(lambda: client.get("/health").status_code == 200, "control plane health")
            print("1. control plane is up")

            agent = client.post("/agents", json={
                "name": "echo-agent",
                "description": "Demo echo agent",
                "command": [sys.executable, str(ROOT / "examples/agents/echo_agent/agent.py")],
                "port": 8000,
            }).json()
            print(f"2. registered agent {agent['name']} ({agent['id']})")

            dep = client.post("/deployments", json={"agent_id": agent["id"], "replicas": 2}).json()
            dep_id = dep["deployment"]["id"]
            print(f"3. deployed 2 replicas ({dep_id})")

            def all_healthy():
                detail = client.get(f"/deployments/{dep_id}").json()
                return (detail["deployment"]["status"] == "running"
                        and all(i["healthy"] for i in detail["instances"]))

            wait_for(all_healthy, "both instances healthy")
            detail = client.get(f"/deployments/{dep_id}").json()
            ports = [i["host_port"] for i in detail["instances"]]
            print(f"4. both instances healthy on host ports {ports}")

            reply = httpx.post(f"http://127.0.0.1:{ports[0]}/invoke",
                               json={"message": "hello agents"}, timeout=5,
                               trust_env=False).json()
            print(f"5. called an instance directly: {reply['reply']}")

            logs = client.get(f"/instances/{detail['instances'][0]['id']}/logs").json()
            print(f"6. instance logs captured ({len(logs['logs'].splitlines())} lines)")

            scaled = client.post(f"/deployments/{dep_id}/scale", json={"replicas": 1}).json()
            wait_for(lambda: len([i for i in client.get(f'/deployments/{dep_id}').json()['instances']
                                  if i['status'] == 'running']) == 1, "scale down to 1")
            print("7. scaled down to 1 replica")

            stopped = client.post(f"/deployments/{dep_id}/stop").json()
            print(f"8. deployment stopped (status={stopped['deployment']['status']})")
        print("\nDemo OK: register -> deploy -> healthy -> call -> logs -> scale -> stop")
    finally:
        server.terminate()
        try:
            server.wait(timeout=5)
        except subprocess.TimeoutExpired:
            server.kill()


if __name__ == "__main__":
    main()
