"""API behaviour, end to end through HTTP with real agent processes."""
from fastapi.testclient import TestClient

from agentdeploy.config import Settings
from agentdeploy.main import create_app

from .conftest import wait_until


def test_full_flow(app, echo_agent_body):
    with TestClient(app) as client:
        assert client.get("/health").json()["status"] == "ok"

        created = client.post("/agents", json=echo_agent_body)
        assert created.status_code == 201
        agent = created.json()

        duplicate = client.post("/agents", json=echo_agent_body)
        assert duplicate.status_code == 409

        dep = client.post("/deployments", json={"agent_id": agent["id"], "replicas": 2})
        assert dep.status_code == 201
        dep_id = dep.json()["deployment"]["id"]

        def healthy():
            report = client.get(f"/deployments/{dep_id}/health").json()
            return report["healthy"] == 2 and report["status"] == "running"

        assert wait_until(healthy)

        logs = client.get(f"/deployments/{dep_id}/instances").json()
        instance_id = logs[0]["id"]
        out = client.get(f"/instances/{instance_id}/logs").json()
        assert "listening on port" in out["logs"]

        scaled = client.post(f"/deployments/{dep_id}/scale", json={"replicas": 1})
        assert scaled.status_code == 200

        stopped = client.post(f"/deployments/{dep_id}/stop")
        assert stopped.json()["deployment"]["status"] == "stopped"

        assert client.delete(f"/deployments/{dep_id}").status_code == 204
        assert client.get(f"/deployments/{dep_id}").status_code == 404


def test_deploy_unknown_agent_is_404(app):
    with TestClient(app) as client:
        resp = client.post("/deployments", json={"agent_id": "nope", "replicas": 1})
        assert resp.status_code == 404


def test_api_key_auth(tmp_path, echo_agent_body):
    settings = Settings(data_dir=tmp_path / "data", runtime="process",
                        api_key="test-secret", reconcile_interval=0, log_format="text")
    with TestClient(create_app(settings)) as client:
        assert client.get("/health").status_code == 200       # probe is open
        assert client.get("/agents").status_code == 401       # no key
        ok = client.get("/agents", headers={"X-API-Key": "test-secret"})
        assert ok.status_code == 200
        bad = client.get("/agents", headers={"X-API-Key": "wrong"})
        assert bad.status_code == 401
