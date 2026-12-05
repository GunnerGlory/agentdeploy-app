"""Runtimes: the two ways an agent instance actually gets started.

- ProcessRuntime starts the agent as a local subprocess. Good for development
  and single-host production.
- DockerRuntime starts the agent as a Docker container. Good for isolation
  and for hosts where agents should not share the host's Python environment.

Both expose the same four operations: start, stop, is_running, logs.
The orchestrator only talks to this interface, never to subprocess/docker
directly. Writing a third runtime (for example Kubernetes) means implementing
these four operations — see docs/development.md.
"""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

from .logging_config import get_logger
from .models import Agent, Deployment, Instance

log = get_logger("runtime")


class RuntimeError_(RuntimeError):
    """Raised when a runtime cannot start or stop an instance."""


class ProcessRuntime:
    name = "process"

    def __init__(self, logs_dir: Path):
        self.logs_dir = logs_dir
        self.logs_dir.mkdir(parents=True, exist_ok=True)
        self._procs: dict[str, subprocess.Popen] = {}

    def _log_path(self, instance_id: str) -> Path:
        return self.logs_dir / f"{instance_id}.log"

    def start(self, agent: Agent, dep: Deployment, inst: Instance, env: dict[str, str]) -> str:
        if not agent.command:
            raise RuntimeError_(
                f"agent '{agent.name}' has no command; the process runtime needs one "
                "(register the agent with a 'command', or use the docker runtime with an 'image')"
            )
        full_env = {**os.environ, **env}
        log_file = open(self._log_path(inst.id), "ab")
        try:
            proc = subprocess.Popen(
                agent.command,
                env=full_env,
                stdout=log_file,
                stderr=subprocess.STDOUT,
                start_new_session=True,
            )
        except OSError as exc:
            raise RuntimeError_(f"could not start '{agent.command[0]}': {exc}") from exc
        self._procs[inst.id] = proc
        log.info("started process instance", extra={"instance_id": inst.id})
        return str(proc.pid)

    def stop(self, inst: Instance) -> None:
        proc = self._procs.pop(inst.id, None)
        if proc is None and inst.handle:
            # Process runtime was restarted; fall back to signalling by pid.
            try:
                os.kill(int(inst.handle), 15)
                return
            except (ProcessLookupError, ValueError):
                return
        if proc and proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                proc.kill()

    def is_running(self, inst: Instance) -> bool:
        proc = self._procs.get(inst.id)
        if proc is not None:
            return proc.poll() is None
        if inst.handle:
            try:
                os.kill(int(inst.handle), 0)
                return True
            except (ProcessLookupError, ValueError):
                return False
        return False

    def logs(self, inst: Instance, tail: int = 100) -> str:
        path = self._log_path(inst.id)
        if not path.exists():
            return ""
        lines = path.read_bytes().decode("utf-8", errors="replace").splitlines()
        return "\n".join(lines[-tail:])


class DockerRuntime:
    name = "docker"

    def __init__(self, logs_dir: Path):  # logs_dir unused; kept for symmetry
        if subprocess.run(["docker", "version"], capture_output=True).returncode != 0:
            raise RuntimeError_("docker CLI not available or daemon not running")

    @staticmethod
    def _container_name(inst: Instance) -> str:
        return f"agentdeploy-{inst.id}"

    def start(self, agent: Agent, dep: Deployment, inst: Instance, env: dict[str, str]) -> str:
        if not agent.image:
            raise RuntimeError_(
                f"agent '{agent.name}' has no image; the docker runtime needs one"
            )
        cmd = ["docker", "run", "-d", "--name", self._container_name(inst),
               "--restart", "no",
               "-p", f"{inst.host_port}:{agent.port}"]
        for key, value in env.items():
            cmd += ["-e", f"{key}={value}"]
        if dep.cpu:
            cmd += ["--cpus", dep.cpu]
        if dep.memory:
            cmd += ["--memory", dep.memory]
        cmd.append(agent.image)
        if agent.command:
            cmd += agent.command
        result = subprocess.run(cmd, capture_output=True, text=True)
        if result.returncode != 0:
            raise RuntimeError_(f"docker run failed: {result.stderr.strip()}")
        container_id = result.stdout.strip()[:12]
        log.info("started container instance", extra={"instance_id": inst.id})
        return container_id

    def stop(self, inst: Instance) -> None:
        subprocess.run(["docker", "rm", "-f", self._container_name(inst)],
                       capture_output=True)

    def is_running(self, inst: Instance) -> bool:
        result = subprocess.run(
            ["docker", "inspect", "-f", "{{.State.Running}}", self._container_name(inst)],
            capture_output=True, text=True)
        return result.returncode == 0 and result.stdout.strip() == "true"

    def logs(self, inst: Instance, tail: int = 100) -> str:
        result = subprocess.run(
            ["docker", "logs", "--tail", str(tail), self._container_name(inst)],
            capture_output=True, text=True)
        return (result.stdout + result.stderr).strip()


def build_runtime(kind: str, logs_dir: Path):
    if kind == "process":
        return ProcessRuntime(logs_dir)
    if kind == "docker":
        return DockerRuntime(logs_dir)
    raise RuntimeError_(f"unknown runtime '{kind}' (expected 'process' or 'docker')")


def free_port(start: int, taken: set[int]) -> int:
    """First port at or after `start` that is not already assigned."""
    import socket

    port = start
    while True:
        if port not in taken:
            with socket.socket() as sock:
                if sock.connect_ex(("127.0.0.1", port)) != 0:
                    return port
        port += 1
