"""Every setting, limit and timeout of the API. Nothing else reads the environment."""

from __future__ import annotations

from datetime import timedelta
from enum import StrEnum
from functools import lru_cache
from pathlib import Path
from typing import Annotated, Literal

from pydantic import Field, HttpUrl, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

APP_DIR = Path(__file__).resolve().parent
REPO_ROOT = APP_DIR.parent.parent

API_PREFIX = "/api/v1"

# Request size limits (security.md, "Limits").
MAX_BODY_BYTES = 256 * 1024
ASR_MAX_AUDIO_BYTES = 2 * 1024 * 1024
# Room for the multipart boundary, part headers and the lang field around the audio.
ASR_MULTIPART_OVERHEAD_BYTES = 64 * 1024
ASR_MAX_AUDIO_SECONDS = 30.0

# LiveKit room policy (security.md, "Authentication & Authorization").
LIVEKIT_TOKEN_TTL = timedelta(minutes=30)
LIVEKIT_ROOM_PREFIX = "conv-"
LIVEKIT_SESSION_PREFIX = "ses_"
LIVEKIT_PARTICIPANT_PREFIX = "counter-"
# The counter device and the inference worker; nobody else joins a conversation.
LIVEKIT_MAX_PARTICIPANTS = 2
LIVEKIT_EMPTY_TIMEOUT_S = 300
LIVEKIT_PUBLISH_SOURCES = ("camera", "microphone")

# vocab.json: index 0 is the CTC blank, index 1 is the false-start token, signs start at 2.
VOCAB_FIRST_SIGN_INDEX = 2

PROMPT_TRANSLATE = "translate_v2"
PROMPT_GLOSS = "gloss_v1"
# One retry after a failed or rejected LLM answer, then LLM_FAILED (api-contract.md).
LLM_MAX_ATTEMPTS = 2
LLM_MAX_OUTPUT_TOKENS = 2048
# Below this, a retry inside the remaining budget cannot realistically return an answer.
LLM_MIN_ATTEMPT_S = 2.0

AZURE_STT_API_VERSION = "2024-11-15"
ELEVENLABS_BASE_URL = "https://api.elevenlabs.io"
ELEVENLABS_OUTPUT_FORMAT = "mp3_44100_128"


class Provider(StrEnum):
    livekit = "livekit"
    llm = "llm"
    stt = "stt"
    tts = "tts"


MOCK_ALL = frozenset(Provider)


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_env: Literal["local", "dev", "prod"]
    # "1" mocks every provider, "0" none, or a comma list such as "livekit,llm,tts" mocks those
    # and calls the rest for real, so each provider can be tested as soon as its key exists.
    mock_providers: Annotated[frozenset[Provider], NoDecode] = frozenset()
    cors_origins: Annotated[list[str], NoDecode]
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"
    # Reverse proxies in front of the API that append to X-Forwarded-For (1 behind Azure
    # Container Apps ingress). 0 trusts no header and keys rate limits on the socket address.
    trusted_proxy_hops: int = Field(default=0, ge=0, le=3)
    model_version: str | None = None

    livekit_url: str | None = None
    livekit_api_key: SecretStr | None = None
    livekit_api_secret: SecretStr | None = None
    livekit_agent_name: str | None = None

    llm_provider: Literal["anthropic"] = "anthropic"
    llm_model: str = "claude-haiku-5-5"
    llm_effort: Literal["low", "medium", "high"] = "low"
    anthropic_api_key: SecretStr | None = None

    elevenlabs_api_key: SecretStr | None = None
    elevenlabs_model: str = "eleven_multilingual_v2"
    elevenlabs_voice_darija: str | None = None
    elevenlabs_voice_arabic: str | None = None
    elevenlabs_voice_french: str | None = None

    azure_speech_key: SecretStr | None = None
    azure_speech_region: str | None = None

    clips_base_url: HttpUrl | None = None
    vocab_url: HttpUrl | None = None

    contracts_dir: Path = REPO_ROOT / "contracts"
    prompts_dir: Path = APP_DIR / "prompts"
    data_dir: Path = APP_DIR / "data"

    llm_timeout_s: float = 10.0
    # All attempts of one /translate or /gloss call together; kept under the front end's 14 s.
    llm_budget_s: float = 12.0
    stt_timeout_s: float = 15.0
    tts_timeout_s: float = 10.0
    livekit_timeout_s: float = 10.0
    vocab_timeout_s: float = 10.0

    rate_limit_sessions: str = "10/minute"
    rate_limit_asr: str = "20/minute"
    rate_limit_llm: str = "30/minute"
    rate_limit_tts: str = "30/minute"
    rate_limit_get: str = "120/minute"

    @field_validator("mock_providers", mode="before")
    @classmethod
    def _parse_mocks(cls, value: object) -> object:
        if isinstance(value, bool):
            return MOCK_ALL if value else frozenset()
        if isinstance(value, str):
            text = value.strip().lower()
            if text in ("1", "true", "all"):
                return MOCK_ALL
            if text in ("", "0", "false", "none"):
                return frozenset()
            return frozenset(part.strip() for part in text.split(",") if part.strip())
        return value

    @field_validator("cors_origins", mode="before")
    @classmethod
    def _split_origins(cls, value: object) -> object:
        if isinstance(value, str):
            return [origin.strip() for origin in value.split(",") if origin.strip()]
        return value

    @field_validator("cors_origins")
    @classmethod
    def _no_wildcard(cls, origins: list[str]) -> list[str]:
        if not origins:
            raise ValueError("CORS_ORIGINS must list at least one origin")
        if any("*" in origin for origin in origins):
            raise ValueError("CORS_ORIGINS must list exact origins, never a wildcard")
        return origins

    @model_validator(mode="after")
    def _check_mode(self) -> Settings:
        # The dev environment may run before every provider key exists; production never fakes.
        if self.mock_providers and self.app_env == "prod":
            raise ValueError("MOCK_PROVIDERS is not allowed with APP_ENV=prod")
        required: dict[str, object] = {}
        if self.is_real(Provider.livekit):
            required |= {
                "LIVEKIT_URL": self.livekit_url,
                "LIVEKIT_API_KEY": self.livekit_api_key,
                "LIVEKIT_API_SECRET": self.livekit_api_secret,
                "LIVEKIT_AGENT_NAME": self.livekit_agent_name,
            }
        if self.is_real(Provider.llm):
            required |= {
                "ANTHROPIC_API_KEY": self.anthropic_api_key,
                "CLIPS_BASE_URL": self.clips_base_url,
                "VOCAB_URL": self.vocab_url,
            }
        if self.is_real(Provider.stt):
            required |= {
                "AZURE_SPEECH_KEY": self.azure_speech_key,
                "AZURE_SPEECH_REGION": self.azure_speech_region,
            }
        if self.is_real(Provider.tts):
            required |= {
                "ELEVENLABS_API_KEY": self.elevenlabs_api_key,
                "ELEVENLABS_VOICE_DARIJA": self.elevenlabs_voice_darija,
                "ELEVENLABS_VOICE_ARABIC": self.elevenlabs_voice_arabic,
                "ELEVENLABS_VOICE_FRENCH": self.elevenlabs_voice_french,
            }
        missing = sorted(name for name, value in required.items() if not value)
        if missing:
            raise ValueError(f"missing settings for real providers: {', '.join(missing)}")
        if self.is_real(Provider.livekit) and not str(self.livekit_url).startswith("wss://"):
            raise ValueError("LIVEKIT_URL must start with wss://")
        if self.clips_base_url is not None and self.clips_base_url.scheme != "https":
            raise ValueError("CLIPS_BASE_URL must be https")
        return self

    def is_real(self, provider: Provider) -> bool:
        return provider not in self.mock_providers

    @property
    def docs_enabled(self) -> bool:
        return self.app_env != "prod"


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()  # type: ignore[call-arg]
