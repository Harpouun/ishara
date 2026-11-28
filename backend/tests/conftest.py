from __future__ import annotations

from collections.abc import AsyncIterator, Iterator
from contextlib import asynccontextmanager
from dataclasses import replace

import pytest
from fastapi.testclient import TestClient

from app.config import Settings, get_settings
from app.main import create_app
from app.ratelimit import limiter
from app.services.catalog import Catalog
from app.services.container import Services, build_services
from app.services.vocab import VocabEntry, Vocabulary

ORIGIN = "http://localhost:3000"


def make_settings(**overrides: object) -> Settings:
    values: dict[str, object] = {
        "app_env": "local",
        "mock_providers": True,
        "cors_origins": ORIGIN,
    }
    values.update(overrides)
    return Settings(_env_file=None, **values)  # type: ignore[call-arg]


def make_vocab() -> Vocabulary:
    glosses = [
        ("blank", "<blank>"),
        ("fs", "<fs>"),
        ("head", "رأس"),
        ("pain", "ألم"),
        ("two_days", "يومان"),
        ("two", "اثنان"),
        ("medicine", "دواء"),
        ("day", "يوم"),
        ("after", "بعد"),
        ("eat", "أكل"),
        ("pill_3", "3 حبات"),
    ]
    return Vocabulary.from_entries(
        [VocabEntry(index=i, gloss_id=g, gloss=label) for i, (g, label) in enumerate(glosses)]
    )


@pytest.fixture(autouse=True)
def _isolation(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    settings = make_settings()
    monkeypatch.setattr("app.ratelimit.get_settings", lambda: settings)
    limiter.reset()
    yield
    get_settings.cache_clear()


@pytest.fixture
def settings() -> Settings:
    return make_settings()


@pytest.fixture
def client(settings: Settings) -> Iterator[TestClient]:
    with TestClient(create_app(settings)) as test_client:
        yield test_client


def client_with(settings: Settings, **service_overrides: object) -> TestClient:
    """A client whose providers are the mock set with some replaced by test doubles."""

    @asynccontextmanager
    async def factory(s: Settings) -> AsyncIterator[Services]:
        async with build_services(s) as services:
            yield replace(services, **service_overrides)

    return TestClient(create_app(settings, services_factory=factory))


@pytest.fixture
def catalog(settings: Settings) -> Catalog:
    return Catalog.load(settings.data_dir)
