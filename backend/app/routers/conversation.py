"""POST /sessions, /translate, /gloss: starting a conversation and the two LLM flows."""

from __future__ import annotations

from fastapi import APIRouter, Request, status

from app.ratelimit import limiter, llm_limit, sessions_limit
from app.routers.deps import ServicesDep
from app.schemas.sessions import Session, SessionCreate
from app.schemas.speech import GlossRequest, GlossResponse
from app.schemas.translate import TranslateRequest, Translation

router = APIRouter()


@router.post("/sessions", response_model=Session, status_code=status.HTTP_201_CREATED)
@limiter.limit(sessions_limit)
async def create_session(request: Request, body: SessionCreate, services: ServicesDep) -> Session:
    services.catalog.require_context(body.context)
    return await services.sessions.create_session(body)


@router.post("/translate", response_model=Translation, response_model_exclude_none=True)
@limiter.limit(llm_limit)
async def translate(request: Request, body: TranslateRequest, services: ServicesDep) -> Translation:
    services.catalog.require_context(body.context)
    return await services.translator.translate(body)


@router.post("/gloss", response_model=GlossResponse)
@limiter.limit(llm_limit)
async def gloss(request: Request, body: GlossRequest, services: ServicesDep) -> GlossResponse:
    services.catalog.require_context(body.context)
    return await services.glosser.gloss(body)
