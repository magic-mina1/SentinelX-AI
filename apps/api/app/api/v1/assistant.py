"""Assistant chat endpoint (AI Security Analyst) with SOC reference RAG."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.auth import CurrentUser, get_current_user
from app.core.config import Settings, get_settings
from app.core.database import get_db
from app.integrations.production_agent_registry import OpenAILogAnalystModel
from app.integrations.soc_references import (
    render_reference_context,
    retrieve_soc_references,
)
from app.models.users import User
from app.repositories.investigation_repository import InvestigationRepository


router = APIRouter()


class AssistantRequest(BaseModel):
    question: str = Field(..., min_length=1, max_length=2000)
    investigation_id: UUID | None = None
    incident_id: UUID | None = None


class AssistantSource(BaseModel):
    title: str
    url: str | None = None
    reference_id: str | None = None


class AssistantResponse(BaseModel):
    answer: str
    sources: list[AssistantSource]


def _llm(settings: Settings) -> OpenAILogAnalystModel:
    key = settings.llm_api_key.get_secret_value().strip() if settings.llm_api_key else ""
    if not key or key.startswith("replace-with-"):
        raise RuntimeError("LLM is not configured on this deployment")
    return OpenAILogAnalystModel(
        api_key=key,
        model=settings.llm_model,
        timeout=settings.llm_timeout_seconds,
        base_url=settings.llm_base_url,
    )


async def _build_investigation_context(
    db: AsyncSession,
    investigation_id: UUID | None,
) -> tuple[str, list[dict]]:
    if not investigation_id:
        return "", []
    repo = InvestigationRepository(db)
    inv = await repo.get_investigation(investigation_id)
    if inv is None:
        return "", []
    evidence = await repo.list_evidence_by_investigation(investigation_id)
    actions = await repo.list_response_actions_by_investigation(investigation_id)
    lines = [
        f"Investigation {inv.id} status={inv.status}",
        f"Evidence items: {len(evidence)}",
    ]
    for ev in evidence[:10]:
        lines.append(f"- evidence[{ev.id}] {ev.evidence_type}: {ev.description}")
    if actions:
        lines.append("Proposed/recorded response actions:")
        for act in actions[:10]:
            lines.append(
                f"- action {act.action_type} status={act.approval_status}: {act.description}"
            )
    return "\n".join(lines), [{"id": str(ev.id), "type": ev.evidence_type} for ev in evidence]


@router.post("/chat", response_model=AssistantResponse)
async def chat(
    req: AssistantRequest,
    current_user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> AssistantResponse:
    # 1. Build SOC reference context (RAG over the reviewed library)
    categories = _categories_from_question(req.question)
    references = retrieve_soc_references(categories)
    reference_block = render_reference_context(references)

    # 2. Build investigation context (when supplied)
    investigation_block, _ = await _build_investigation_context(db, req.investigation_id)

    # 3. Compose the prompt (plain text, no user-supplied markup is trusted)
    prompt = (
        "You are SentinelX AI Security Analyst. Answer ONLY using the context below. "
        "If the context does not contain the answer, say explicitly that the information is not available. "
        "Never fabricate evidence IDs. Do not propose executing actions; this assistant only explains.\n\n"
        f"{reference_block}\n\n"
    )
    if investigation_block:
        prompt += f"Investigation context:\n{investigation_block}\n\n"
    prompt += f"Analyst question: {req.question}\nAnswer:"

    # 4. Call LLM
    answer = _llm(settings).invoke(prompt, response_format=None)

    # 5. Return answer + sources (reference IDs and titles are public metadata)
    return AssistantResponse(
        answer=answer,
        sources=[
            AssistantSource(title=r.title, url=r.url, reference_id=r.id)
            for r in references
        ],
    )


def _categories_from_question(question: str) -> list[str | None]:
    """Very small keyword hint so retrieve_soc_references picks relevant notes."""
    q = question.casefold()
    hints: list[str | None] = []
    if any(token in q for token in ("login", "ssh", "auth", "brute", "password", "t1110")):
        hints.append("authentication_failure")
    if any(token in q for token in ("process", "exec", "privilege", "malware", "ransom")):
        hints.append("process_execution")
    return hints