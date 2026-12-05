"""Data models shared by the API, the store, and the orchestrator.

Plain-language version (see docs/concepts.md):
- An *agent* is a registered program that can be run.
- A *deployment* says "run this agent, this many copies, with these settings".
- An *instance* is one running copy of an agent.
"""
from __future__ import annotations

import enum
import uuid
from datetime import datetime, timezone

from pydantic import BaseModel, Field, field_validator


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def new_id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:12]}"


class DeploymentStatus(str, enum.Enum):
    PENDING = "pending"      # known about, not yet reconciled
    RUNNING = "running"      # all replicas healthy
    DEGRADED = "degraded"    # some replicas missing or unhealthy
    STOPPED = "stopped"      # intentionally stopped by the user
    FAILED = "failed"        # could not be started at all


class InstanceStatus(str, enum.Enum):
    STARTING = "starting"
    RUNNING = "running"
    UNHEALTHY = "unhealthy"
    EXITED = "exited"
    STOPPED = "stopped"


class AgentCreate(BaseModel):
    """What a user sends to register an agent."""

    name: str = Field(min_length=1, max_length=80)
    description: str = ""
    image: str | None = None                 # container image (docker runtime)
    command: list[str] | None = None         # command line (process runtime)
    port: int = 8000                         # port the agent listens on inside its runtime
    health_path: str = "/health"
    env: dict[str, str] = Field(default_factory=dict)

    @field_validator("name")
    @classmethod
    def name_is_slug(cls, v: str) -> str:
        slug = v.strip().lower().replace(" ", "-")
        if not all(c.isalnum() or c in "-_" for c in slug):
            raise ValueError("name may only contain letters, digits, '-' and '_'")
        return slug


class Agent(AgentCreate):
    id: str
    created_at: datetime


class DeploymentCreate(BaseModel):
    agent_id: str
    replicas: int = Field(default=1, ge=0, le=50)
    env: dict[str, str] = Field(default_factory=dict)   # overrides agent env
    cpu: str | None = None                              # e.g. "500m" (docker runtime)
    memory: str | None = None                           # e.g. "512m" (docker runtime)


class ScaleRequest(BaseModel):
    replicas: int = Field(ge=0, le=50)


class Deployment(BaseModel):
    id: str
    agent_id: str
    replicas: int
    env: dict[str, str] = Field(default_factory=dict)
    cpu: str | None = None
    memory: str | None = None
    status: DeploymentStatus = DeploymentStatus.PENDING
    created_at: datetime
    updated_at: datetime


class Instance(BaseModel):
    id: str
    deployment_id: str
    index: int
    status: InstanceStatus = InstanceStatus.STARTING
    host_port: int | None = None       # port on the host that reaches this instance
    handle: str | None = None          # pid (process runtime) or container id (docker)
    started_at: datetime | None = None
    last_health_at: datetime | None = None
    healthy: bool = False
    restarts: int = 0


class DeploymentDetail(BaseModel):
    deployment: Deployment
    instances: list[Instance]


class HealthReport(BaseModel):
    deployment_id: str
    desired: int
    running: int
    healthy: int
    status: DeploymentStatus
