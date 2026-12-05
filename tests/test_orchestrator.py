"""Orchestrator behaviour, exercised against real subprocess instances."""
import os
import signal
import time

from agentdeploy.models import Deployment, new_id, utcnow
from agentdeploy.orchestrator import Orchestrator
from agentdeploy.runtime import ProcessRuntime
from agentdeploy.store import Store

from .conftest import wait_until


def _setup(settings, echo_agent_body):
    store = Store(settings.db_path)
    runtime = ProcessRuntime(settings.logs_dir)
    orch = Orchestrator(store, runtime, settings)
    from agentdeploy.models import Agent
    agent = Agent(id=new_id("agent"), created_at=utcnow(), **echo_agent_body)
    store.save_agent(agent)
    dep = Deployment(id=new_id("dep"), agent_id=agent.id, replicas=2,
                     created_at=utcnow(), updated_at=utcnow())
    store.save_deployment(dep)
    return store, orch, dep


def test_deploy_reaches_running_and_scales(settings, echo_agent_body):
    store, orch, dep = _setup(settings, echo_agent_body)
    try:
        orch.reconcile_deployment(dep)
        assert wait_until(lambda: orch.reconcile_deployment(
            store.get_deployment(dep.id)).status.value == "running")
        instances = store.list_instances(dep.id)
        assert len([i for i in instances if i.healthy]) == 2
        ports = {i.host_port for i in instances}
        assert len(ports) == 2  # no port clashes

        # Scale down to one.
        dep = store.get_deployment(dep.id)
        dep.replicas = 1
        store.save_deployment(dep)
        orch.reconcile_deployment(dep)
        active = [i for i in store.list_instances(dep.id) if i.status.value == "running"]
        assert len(active) == 1

        # Stop everything.
        orch.stop_deployment(store.get_deployment(dep.id))
        assert store.get_deployment(dep.id).status.value == "stopped"
    finally:
        orch.stop_deployment(store.get_deployment(dep.id))
        store.close()


def test_dead_instance_is_replaced(settings, echo_agent_body):
    store, orch, dep = _setup(settings, echo_agent_body)
    try:
        assert wait_until(lambda: orch.reconcile_deployment(
            store.get_deployment(dep.id)).status.value == "running")
        victim = store.list_instances(dep.id)[0]
        os.kill(int(victim.handle), signal.SIGKILL)
        time.sleep(0.5)  # let the process actually die before reconciling

        def replaced():
            orch.reconcile_deployment(store.get_deployment(dep.id))
            current = store.list_instances(dep.id)
            old = next(i for i in current if i.id == victim.id)
            healthy = [i for i in current if i.healthy]
            return old.status.value == "exited" and len(healthy) == 2

        assert wait_until(replaced)
    finally:
        orch.stop_deployment(store.get_deployment(dep.id))
        store.close()
