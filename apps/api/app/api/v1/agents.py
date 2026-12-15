"""Agents status endpoint (real last run from agent_runs, no invented metrics)."""

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.security import require_roles
from app.repositories.investigation_repository import InvestigationRepository
from app.schemas.investigations import AgentStatusOut

router = APIRouter()

# The five agents registered in ai/agents/__init__.py (build_registry).
AGENT_NAMES: tuple[str, ...] = (
    "log_analyst",
    "correlation_agent",
    "threat_hunter",
    "incident_analyst",
    "response_advisor",
)


@router.get("/status", response_model=list[AgentStatusOut])
async def agents_status(
    _user=Depends(require_roles("admin", "analyst", "viewer")),
    db: AsyncSession = Depends(get_db),
) -> list[AgentStatusOut]:
    repo = InvestigationRepository(db)
    rows: list[AgentStatusOut] = []
    for name in AGENT_NAMES:
        latest = await repo.latest_agent_run(name)
        count = await repo.count_agent_runs(name)
        if latest is None:
            rows.append(AgentStatusOut(agent_name=name, last_status=None, run_count=0))
        else:
            rows.append(
                AgentStatusOut(
                    agent_name=name,
                    last_status=latest.status,
                    last_run_at=latest.started_at,
                    duration_ms=latest.duration_ms,
                    run_count=count,
                )
            )
    return rows
