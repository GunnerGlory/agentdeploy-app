"""The control plane API.

Run it with:  python -m agentdeploy
Interactive API docs are served at /docs once it is running.
"""
from __future__ import annotations

from contextlib import asynccontextmanager

import uvicorn
from fastapi import Depends, FastAPI, HTTPException, Query, Response

from . import __version__
from .auth import require_api_key
from .config import Settings, load_settings
from .logging_config import get_logger, setup_logging
from .models import (
    Agent,
    AgentCreate,
    Deployment,
    DeploymentCreate,
    DeploymentDetail,
    HealthReport,
    Instance,
    ScaleRequest,
    new_id,
    utcnow,
)
from .orchestrator import Orchestrator
from .runtime import build_runtime
from .store import Store

log = get_logger("api")


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or load_settings()
    settings.data_dir.mkdir(parents=True, exist_ok=True)
    store = Store(settings.db_path)
    runtime = build_runtime(settings.runtime, settings.logs_dir)
    orchestrator = Orchestrator(store, runtime, settings)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        if not settings.api_key:
            log.warning("AGENTDEPLOY_API_KEY is not set: API auth is DISABLED (dev mode)")
        log.info("agentdeploy %s listening (runtime=%s)", __version__, settings.runtime)
        orchestrator.start_loop()
        yield
        orchestrator.stop_loop()
        store.close()

    app = FastAPI(
        title="AgentDeploy",
        version=__version__,
        description="Deploy and run multi-agent systems. See docs/ for the full guide.",
        lifespan=lifespan,
        dependencies=[Depends(require_api_key)],
    )
    app.state.settings = settings
    app.state.store = store
    app.state.orchestrator = orchestrator

    # -- system ------------------------------------------------------------
    @app.get("/")
    def root():
        return {"name": "agentdeploy", "version": __version__, "api_docs": "/docs"}

    @app.get("/health")
    def health():
        deps = store.list_deployments()
        return {"status": "ok", "version": __version__, "deployments": len(deps)}

    @app.get("/metrics")
    def metrics():
        """Plain-text counters in Prometheus format, for scraping or eyeballing."""
        lines = ["# agentdeploy metrics"]
        by_status: dict[str, int] = {}
        running = healthy = 0
        for dep in store.list_deployments():
            by_status[dep.status.value] = by_status.get(dep.status.value, 0) + 1
            for inst in store.list_instances(dep.id):
                running += inst.status.value == "running"
                healthy += inst.healthy
        for status, count in sorted(by_status.items()):
            lines.append(f'agentdeploy_deployments{{status="{status}"}} {count}')
        lines.append(f"agentdeploy_instances_running {running}")
        lines.append(f"agentdeploy_instances_healthy {healthy}")
        return Response("\n".join(lines) + "\n", media_type="text/plain")

    # -- agents --------------------------------------------------------------
    @app.post("/agents", response_model=Agent, status_code=201)
    def register_agent(body: AgentCreate):
        if store.get_agent_by_name(body.name):
            raise HTTPException(409, f"an agent named '{body.name}' already exists")
        agent = Agent(id=new_id("agent"), created_at=utcnow(), **body.model_dump())
        store.save_agent(agent)
        log.info("agent registered", extra={"agent_id": agent.id})
        return agent

    @app.get("/agents", response_model=list[Agent])
    def list_agents():
        return store.list_agents()

    @app.get("/agents/{agent_id}", response_model=Agent)
    def get_agent(agent_id: str):
        agent = store.get_agent(agent_id) or store.get_agent_by_name(agent_id)
        if not agent:
            raise HTTPException(404, "agent not found")
        return agent

    @app.delete("/agents/{agent_id}", status_code=204)
    def delete_agent(agent_id: str):
        agent = store.get_agent(agent_id) or store.get_agent_by_name(agent_id)
        if not agent:
            raise HTTPException(404, "agent not found")
        if any(d.agent_id == agent.id for d in store.list_deployments()):
            raise HTTPException(409, "agent still has deployments; delete those first")
        store.delete_agent(agent.id)

    # -- deployments ---------------------------------------------------------
    @app.post("/deployments", response_model=DeploymentDetail, status_code=201)
    def create_deployment(body: DeploymentCreate):
        agent = store.get_agent(body.agent_id) or store.get_agent_by_name(body.agent_id)
        if not agent:
            raise HTTPException(404, f"agent '{body.agent_id}' not found")
        dep = Deployment(
            id=new_id("dep"), agent_id=agent.id, created_at=utcnow(), updated_at=utcnow(),
            **body.model_dump(exclude={"agent_id"}),
        )
        store.save_deployment(dep)
        dep = orchestrator.reconcile_deployment(dep)
        log.info("deployment created", extra={"deployment_id": dep.id, "agent_id": agent.id})
        return DeploymentDetail(deployment=dep, instances=store.list_instances(dep.id))

    @app.get("/deployments", response_model=list[Deployment])
    def list_deployments():
        return store.list_deployments()

    @app.get("/deployments/{dep_id}", response_model=DeploymentDetail)
    def get_deployment(dep_id: str):
        dep = _must_get_deployment(store, dep_id)
        return DeploymentDetail(deployment=dep, instances=store.list_instances(dep.id))

    @app.post("/deployments/{dep_id}/scale", response_model=DeploymentDetail)
    def scale_deployment(dep_id: str, body: ScaleRequest):
        dep = _must_get_deployment(store, dep_id)
        dep.replicas = body.replicas
        if dep.status.value == "stopped" and body.replicas > 0:
            dep.status = dep.status.PENDING
        store.save_deployment(dep)
        dep = orchestrator.reconcile_deployment(dep)
        return DeploymentDetail(deployment=dep, instances=store.list_instances(dep.id))

    @app.post("/deployments/{dep_id}/stop", response_model=DeploymentDetail)
    def stop_deployment(dep_id: str):
        dep = orchestrator.stop_deployment(_must_get_deployment(store, dep_id))
        return DeploymentDetail(deployment=dep, instances=store.list_instances(dep.id))

    @app.post("/deployments/{dep_id}/restart", response_model=DeploymentDetail)
    def restart_deployment(dep_id: str):
        dep = orchestrator.restart_deployment(_must_get_deployment(store, dep_id))
        return DeploymentDetail(deployment=dep, instances=store.list_instances(dep.id))

    @app.delete("/deployments/{dep_id}", status_code=204)
    def delete_deployment(dep_id: str):
        orchestrator.delete_deployment(_must_get_deployment(store, dep_id))

    @app.get("/deployments/{dep_id}/health", response_model=HealthReport)
    def deployment_health(dep_id: str):
        dep = _must_get_deployment(store, dep_id)
        orchestrator.reconcile_deployment(dep)
        return orchestrator.health_report(store.get_deployment(dep_id))

    @app.get("/deployments/{dep_id}/instances", response_model=list[Instance])
    def list_instances(dep_id: str):
        _must_get_deployment(store, dep_id)
        return store.list_instances(dep_id)

    @app.get("/instances/{instance_id}/logs")
    def instance_logs(instance_id: str, tail: int = Query(default=100, ge=1, le=5000)):
        inst = store.get_instance(instance_id)
        if not inst:
            raise HTTPException(404, "instance not found")
        return {"instance_id": instance_id, "logs": runtime.logs(inst, tail)}

    return app


def _must_get_deployment(store: Store, dep_id: str) -> Deployment:
    dep = store.get_deployment(dep_id)
    if not dep:
        raise HTTPException(404, "deployment not found")
    return dep


def run() -> None:
    settings = load_settings()
    setup_logging(settings.log_format)
    uvicorn.run(create_app(settings), host="0.0.0.0", port=settings.port)


if __name__ == "__main__":
    run()
