"""The orchestrator: keeps reality matching what the user asked for.

This is the heart of the system. Users declare intent ("run 3 copies of this
agent"). The orchestrator compares intent with reality — how many instances
exist, whether their processes are alive, whether they answer health checks —
and fixes the difference: starts missing instances, stops extra ones, and
replaces dead or unhealthy ones. It runs on a timer (the "reconcile loop")
and also immediately whenever the API changes something.
"""
from __future__ import annotations

import threading
import time

import httpx

from .config import Settings
from .logging_config import get_logger
from .models import (
    Deployment,
    DeploymentStatus,
    HealthReport,
    Instance,
    InstanceStatus,
    new_id,
    utcnow,
)
from .runtime import RuntimeError_, free_port
from .store import Store

log = get_logger("orchestrator")

# An instance younger than this is still starting up; don't judge its health.
STARTUP_GRACE_SECONDS = 3.0


class Orchestrator:
    def __init__(self, store: Store, runtime, settings: Settings):
        self.store = store
        self.runtime = runtime
        self.settings = settings
        self._lock = threading.Lock()
        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None

    # -- lifecycle ---------------------------------------------------------
    def start_loop(self) -> None:
        if self.settings.reconcile_interval <= 0:
            return
        self._thread = threading.Thread(target=self._loop, daemon=True, name="reconciler")
        self._thread.start()

    def stop_loop(self) -> None:
        self._stop_event.set()
        if self._thread:
            self._thread.join(timeout=2)

    def _loop(self) -> None:
        while not self._stop_event.wait(self.settings.reconcile_interval):
            try:
                self.reconcile_all()
            except Exception:  # one bad deployment must not kill the loop
                log.exception("reconcile pass failed")

    # -- public operations (called by the API) ------------------------------
    def reconcile_all(self) -> None:
        for dep in self.store.list_deployments():
            if dep.status != DeploymentStatus.STOPPED:
                self.reconcile_deployment(dep)

    def reconcile_deployment(self, dep: Deployment) -> Deployment:
        with self._lock:
            return self._reconcile(dep)

    def stop_deployment(self, dep: Deployment) -> Deployment:
        with self._lock:
            for inst in self.store.list_instances(dep.id):
                if inst.status not in (InstanceStatus.STOPPED, InstanceStatus.EXITED):
                    self.runtime.stop(inst)
                    inst.status = InstanceStatus.STOPPED
                    inst.healthy = False
                    self.store.save_instance(inst)
            dep.status = DeploymentStatus.STOPPED
            dep.updated_at = utcnow()
            self.store.save_deployment(dep)
            return dep

    def restart_deployment(self, dep: Deployment) -> Deployment:
        with self._lock:
            for inst in self.store.list_instances(dep.id):
                self.runtime.stop(inst)
                self.store.delete_instance(inst.id)
            dep.status = DeploymentStatus.PENDING
            dep.updated_at = utcnow()
            self.store.save_deployment(dep)
        return self.reconcile_deployment(dep)

    def delete_deployment(self, dep: Deployment) -> None:
        self.stop_deployment(dep)
        for inst in self.store.list_instances(dep.id):
            self.store.delete_instance(inst.id)
        self.store.delete_deployment(dep.id)

    def health_report(self, dep: Deployment) -> HealthReport:
        instances = self.store.list_instances(dep.id)
        running = sum(1 for i in instances if i.status == InstanceStatus.RUNNING)
        healthy = sum(1 for i in instances if i.healthy)
        return HealthReport(
            deployment_id=dep.id,
            desired=dep.replicas,
            running=running,
            healthy=healthy,
            status=dep.status,
        )

    # -- the reconcile pass --------------------------------------------------
    def _reconcile(self, dep: Deployment) -> Deployment:
        agent = self.store.get_agent(dep.agent_id)
        if agent is None:
            dep.status = DeploymentStatus.FAILED
            dep.updated_at = utcnow()
            self.store.save_deployment(dep)
            return dep

        instances = self.store.list_instances(dep.id)
        active: list[Instance] = []
        for inst in instances:
            if inst.status in (InstanceStatus.STOPPED,):
                continue
            if not self.runtime.is_running(inst):
                if inst.status != InstanceStatus.EXITED:
                    inst.status = InstanceStatus.EXITED
                    inst.healthy = False
                    self.store.save_instance(inst)
                    log.warning("instance exited", extra={"instance_id": inst.id})
                continue
            active.append(inst)

        # Health-check live instances (after the startup grace period).
        for inst in active:
            age = (utcnow() - inst.started_at).total_seconds() if inst.started_at else 999
            if age < STARTUP_GRACE_SECONDS:
                continue
            ok = self._check_health(agent, inst)
            inst.healthy = ok
            inst.last_health_at = utcnow()
            inst.status = InstanceStatus.RUNNING if ok else InstanceStatus.UNHEALTHY
            self.store.save_instance(inst)

        # Replace unhealthy instances in place.
        for inst in list(active):
            if inst.status == InstanceStatus.UNHEALTHY:
                if not self.runtime.is_running(inst):
                    # It died between the liveness check and the health
                    # check. Don't restart a corpse in place — mark it
                    # exited and let scale-up replace it below.
                    inst.status = InstanceStatus.EXITED
                    inst.healthy = False
                    self.store.save_instance(inst)
                    active.remove(inst)
                    continue
                self.runtime.stop(inst)
                inst.restarts += 1
                try:
                    inst.handle = self.runtime.start(agent, dep, inst, self._instance_env(agent, dep, inst))
                    inst.status = InstanceStatus.STARTING
                    inst.started_at = utcnow()
                    inst.healthy = False
                except RuntimeError_ as exc:
                    log.error("restart failed: %s", exc, extra={"instance_id": inst.id})
                    inst.status = InstanceStatus.EXITED
                    active.remove(inst)
                self.store.save_instance(inst)

        # Scale down: stop the highest-index instances first.
        active.sort(key=lambda i: i.index)
        while len(active) > dep.replicas:
            inst = active.pop()
            self.runtime.stop(inst)
            inst.status = InstanceStatus.STOPPED
            inst.healthy = False
            self.store.save_instance(inst)

        # Scale up: start new instances with the next free indexes and ports.
        if len(active) < dep.replicas:
            used_indexes = {i.index for i in instances}
            taken_ports = {
                i.host_port for d in self.store.list_deployments()
                for i in self.store.list_instances(d.id) if i.host_port
            }
            next_index = 0
            while len(active) < dep.replicas:
                while next_index in used_indexes:
                    next_index += 1
                inst = Instance(
                    id=new_id("inst"), deployment_id=dep.id, index=next_index,
                    host_port=free_port(self.settings.base_port, taken_ports),
                )
                taken_ports.add(inst.host_port)
                used_indexes.add(next_index)
                try:
                    inst.handle = self.runtime.start(agent, dep, inst, self._instance_env(agent, dep, inst))
                    inst.status = InstanceStatus.STARTING
                    inst.started_at = utcnow()
                except RuntimeError_ as exc:
                    log.error("start failed: %s", exc, extra={"instance_id": inst.id})
                    inst.status = InstanceStatus.EXITED
                self.store.save_instance(inst)
                if inst.status != InstanceStatus.EXITED:
                    active.append(inst)
                next_index += 1

        # Derive the deployment status from what is actually true now.
        healthy = sum(1 for i in active if i.healthy)
        if dep.replicas == 0:
            dep.status = DeploymentStatus.STOPPED
        elif healthy == dep.replicas:
            dep.status = DeploymentStatus.RUNNING
        elif active:
            dep.status = DeploymentStatus.DEGRADED
        else:
            dep.status = DeploymentStatus.FAILED if instances else DeploymentStatus.PENDING
        dep.updated_at = utcnow()
        self.store.save_deployment(dep)
        return dep

    # -- helpers -------------------------------------------------------------
    def _instance_env(self, agent, dep: Deployment, inst: Instance) -> dict[str, str]:
        # Inside Docker the agent keeps its own port; on the host (process
        # runtime) it must use the assigned host port so instances don't clash.
        port = agent.port if self.runtime.name == "docker" else inst.host_port
        env = {
            **agent.env,
            **dep.env,
            "PORT": str(port),
            "AGENT_NAME": agent.name,
            "AGENT_ID": agent.id,
            "DEPLOYMENT_ID": dep.id,
            "INSTANCE_ID": inst.id,
            "INSTANCE_INDEX": str(inst.index),
        }
        return env

    def _check_health(self, agent, inst: Instance) -> bool:
        url = f"http://127.0.0.1:{inst.host_port}{agent.health_path}"
        try:
            # trust_env=False: health checks are internal and must never be
            # routed through HTTP_PROXY-style environment settings.
            with httpx.Client(trust_env=False, timeout=self.settings.health_timeout) as client:
                resp = client.get(url)
            return resp.status_code == 200
        except httpx.HTTPError:
            return False
