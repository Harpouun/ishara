from __future__ import annotations

import pytest
from pydantic import ValidationError

from tests.conftest import make_settings


def test_wildcard_cors_rejected() -> None:
    with pytest.raises(ValidationError):
        make_settings(cors_origins="*")


def test_mock_only_in_local() -> None:
    with pytest.raises(ValidationError, match="only allowed with APP_ENV=local"):
        make_settings(app_env="dev")


def test_real_mode_requires_provider_settings() -> None:
    with pytest.raises(ValidationError, match="ANTHROPIC_API_KEY"):
        make_settings(mock_providers=False)


def test_origins_split_from_env_string() -> None:
    settings = make_settings(cors_origins="http://localhost:3000, https://app.example")
    assert settings.cors_origins == ["http://localhost:3000", "https://app.example"]
