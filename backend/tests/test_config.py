from __future__ import annotations

import pytest
from pydantic import ValidationError

from app.config import Provider
from tests.conftest import make_settings


def test_wildcard_cors_rejected() -> None:
    with pytest.raises(ValidationError):
        make_settings(cors_origins="*")


def test_mock_refused_in_prod() -> None:
    with pytest.raises(ValidationError, match="not allowed with APP_ENV=prod"):
        make_settings(app_env="prod")


def test_mock_allowed_in_dev() -> None:
    assert make_settings(app_env="dev", mock_providers="1").mock_providers


def test_real_mode_requires_provider_settings() -> None:
    with pytest.raises(ValidationError, match="ANTHROPIC_API_KEY"):
        make_settings(mock_providers=False)


def test_origins_split_from_env_string() -> None:
    settings = make_settings(cors_origins="http://localhost:3000, https://app.example")
    assert settings.cors_origins == ["http://localhost:3000", "https://app.example"]


def test_partial_mock_requires_only_the_real_providers_settings() -> None:
    settings = make_settings(
        mock_providers="livekit,llm,tts", azure_speech_key="k", azure_speech_region="westeurope"
    )
    assert settings.is_real(Provider.stt)
    assert not settings.is_real(Provider.llm)


def test_partial_mock_names_what_the_real_provider_lacks() -> None:
    with pytest.raises(ValidationError, match="AZURE_SPEECH_KEY") as exc:
        make_settings(mock_providers="livekit,llm,tts")
    assert "ANTHROPIC_API_KEY" not in str(exc.value)


def test_unknown_provider_name_rejected() -> None:
    with pytest.raises(ValidationError):
        make_settings(mock_providers="livekit,speech")


def test_one_means_mock_everything() -> None:
    assert not any(make_settings(mock_providers="1").is_real(p) for p in Provider)
