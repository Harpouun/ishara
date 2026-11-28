"""GET /health, GET /contexts, GET /phrases/{context}."""

from __future__ import annotations

from fastapi import APIRouter, Path, Request

from app import __version__
from app.ratelimit import get_limit, limiter
from app.routers.deps import ServicesDep
from app.schemas.catalog import Context, Health, Phrase

router = APIRouter()


@router.get("/health", response_model=Health)
async def get_health(services: ServicesDep) -> Health:
    return Health(status="ok", version=__version__, model_version=services.model_version)


@router.get("/contexts", response_model=list[Context])
@limiter.limit(get_limit)
async def list_contexts(request: Request, services: ServicesDep) -> list[Context]:
    return list(services.catalog.contexts)


@router.get("/phrases/{context}", response_model=list[Phrase])
@limiter.limit(get_limit)
async def list_phrases(
    request: Request,
    services: ServicesDep,
    context: str = Path(pattern=r"^[a-z][a-z_]{1,31}$"),
) -> list[Phrase]:
    return list(services.catalog.phrases_for(context))
