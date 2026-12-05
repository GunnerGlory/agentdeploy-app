"""Command-line client for a running AgentDeploy control plane.

Examples:
    agentdeploy-cli agents list
    agentdeploy-cli deploy echo-agent --replicas 3
    agentdeploy-cli logs inst_ab12cd34ef56

Talks to AGENTDEPLOY_URL (default http://localhost:8083) and sends
AGENTDEPLOY_API_KEY as the X-API-Key header when set.
"""
from __future__ import annotations

import argparse
import json
import os
import sys

import httpx


def _client() -> httpx.Client:
    base = os.environ.get("AGENTDEPLOY_URL", "http://localhost:8083")
    key = os.environ.get("AGENTDEPLOY_API_KEY", "")
    headers = {"X-API-Key": key} if key else {}
    # trust_env=False: the control plane is a local/cluster-internal service;
    # never route its traffic through proxy environment variables.
    return httpx.Client(base_url=base, headers=headers, timeout=15, trust_env=False)


def _show(resp: httpx.Response) -> int:
    if resp.status_code >= 400:
        print(f"error {resp.status_code}: {resp.text}", file=sys.stderr)
        return 1
    try:
        print(json.dumps(resp.json(), indent=2))
    except ValueError:
        print(resp.text)
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="agentdeploy-cli")
    sub = parser.add_subparsers(dest="cmd", required=True)

    agents = sub.add_parser("agents").add_subparsers(dest="sub", required=True)
    agents.add_parser("list")
    add = agents.add_parser("add")
    add.add_argument("name")
    add.add_argument("--image")
    add.add_argument("--command", nargs="+")
    add.add_argument("--port", type=int, default=8000)
    add.add_argument("--description", default="")

    deps = sub.add_parser("deployments").add_subparsers(dest="sub", required=True)
    deps.add_parser("list")
    show = deps.add_parser("show"); show.add_argument("id")
    scale = deps.add_parser("scale"); scale.add_argument("id"); scale.add_argument("replicas", type=int)
    stop = deps.add_parser("stop"); stop.add_argument("id")

    deploy = sub.add_parser("deploy")
    deploy.add_argument("agent", help="agent id or name")
    deploy.add_argument("--replicas", type=int, default=1)

    logs = sub.add_parser("logs")
    logs.add_argument("instance_id")
    logs.add_argument("--tail", type=int, default=100)

    args = parser.parse_args(argv)
    with _client() as client:
        if args.cmd == "agents" and args.sub == "list":
            return _show(client.get("/agents"))
        if args.cmd == "agents" and args.sub == "add":
            body = {"name": args.name, "image": args.image, "command": args.command,
                    "port": args.port, "description": args.description}
            return _show(client.post("/agents", json=body))
        if args.cmd == "deployments" and args.sub == "list":
            return _show(client.get("/deployments"))
        if args.cmd == "deployments" and args.sub == "show":
            return _show(client.get(f"/deployments/{args.id}"))
        if args.cmd == "deployments" and args.sub == "scale":
            return _show(client.post(f"/deployments/{args.id}/scale",
                                     json={"replicas": args.replicas}))
        if args.cmd == "deployments" and args.sub == "stop":
            return _show(client.post(f"/deployments/{args.id}/stop"))
        if args.cmd == "deploy":
            return _show(client.post("/deployments",
                                     json={"agent_id": args.agent, "replicas": args.replicas}))
        if args.cmd == "logs":
            return _show(client.get(f"/instances/{args.instance_id}/logs",
                                    params={"tail": args.tail}))
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
