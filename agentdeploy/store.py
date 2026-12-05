"""SQLite-backed storage.

Deliberately simple: one table per record type, the record stored as JSON.
SQLite is the right size for a single-host control plane; the Store class is
the only place that knows SQL, so swapping in Postgres later is one file.
"""
from __future__ import annotations

import sqlite3
import threading
from pathlib import Path

from .models import Agent, Deployment, Instance


class Store:
    def __init__(self, db_path: Path):
        db_path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(db_path, check_same_thread=False)
        self._conn.execute("PRAGMA journal_mode=WAL")
        self._lock = threading.Lock()
        self._conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS agents (
                id TEXT PRIMARY KEY, name TEXT UNIQUE, data TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS deployments (
                id TEXT PRIMARY KEY, agent_id TEXT, data TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS instances (
                id TEXT PRIMARY KEY, deployment_id TEXT, data TEXT NOT NULL);
            """
        )
        self._conn.commit()

    # -- generic helpers -------------------------------------------------
    def _put(self, table: str, key: str, extra: str, data: str) -> None:
        with self._lock:
            self._conn.execute(
                f"INSERT OR REPLACE INTO {table} VALUES (?, ?, ?)", (key, extra, data)
            )
            self._conn.commit()

    def _get(self, table: str, key: str) -> str | None:
        row = self._conn.execute(
            f"SELECT data FROM {table} WHERE id = ?", (key,)
        ).fetchone()
        return row[0] if row else None

    def _all(self, table: str) -> list[str]:
        return [r[0] for r in self._conn.execute(f"SELECT data FROM {table}")]

    def _delete(self, table: str, key: str) -> None:
        with self._lock:
            self._conn.execute(f"DELETE FROM {table} WHERE id = ?", (key,))
            self._conn.commit()

    # -- agents ----------------------------------------------------------
    def save_agent(self, agent: Agent) -> None:
        self._put("agents", agent.id, agent.name, agent.model_dump_json())

    def get_agent(self, agent_id: str) -> Agent | None:
        raw = self._get("agents", agent_id)
        return Agent.model_validate_json(raw) if raw else None

    def get_agent_by_name(self, name: str) -> Agent | None:
        row = self._conn.execute(
            "SELECT data FROM agents WHERE name = ?", (name,)
        ).fetchone()
        return Agent.model_validate_json(row[0]) if row else None

    def list_agents(self) -> list[Agent]:
        return [Agent.model_validate_json(r) for r in self._all("agents")]

    def delete_agent(self, agent_id: str) -> None:
        self._delete("agents", agent_id)

    # -- deployments -------------------------------------------------------
    def save_deployment(self, dep: Deployment) -> None:
        self._put("deployments", dep.id, dep.agent_id, dep.model_dump_json())

    def get_deployment(self, dep_id: str) -> Deployment | None:
        raw = self._get("deployments", dep_id)
        return Deployment.model_validate_json(raw) if raw else None

    def list_deployments(self) -> list[Deployment]:
        return [Deployment.model_validate_json(r) for r in self._all("deployments")]

    def delete_deployment(self, dep_id: str) -> None:
        self._delete("deployments", dep_id)

    # -- instances ---------------------------------------------------------
    def save_instance(self, inst: Instance) -> None:
        self._put("instances", inst.id, inst.deployment_id, inst.model_dump_json())

    def get_instance(self, inst_id: str) -> Instance | None:
        raw = self._get("instances", inst_id)
        return Instance.model_validate_json(raw) if raw else None

    def list_instances(self, deployment_id: str) -> list[Instance]:
        rows = self._conn.execute(
            "SELECT data FROM instances WHERE deployment_id = ?", (deployment_id,)
        ).fetchall()
        out = [Instance.model_validate_json(r[0]) for r in rows]
        return sorted(out, key=lambda i: i.index)

    def delete_instance(self, inst_id: str) -> None:
        self._delete("instances", inst_id)

    def close(self) -> None:
        self._conn.close()
