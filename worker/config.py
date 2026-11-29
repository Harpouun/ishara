"""Every setting, limit and timeout of the worker. Nothing else reads the environment."""

from __future__ import annotations

from functools import lru_cache
from typing import Literal

from pydantic import Field, HttpUrl, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# Data channel and track names shared with the front end (api-contract.md, architecture.md).
DATA_TOPIC = "ishara"
PROTOCOL_VERSION = 1
SIGN_CAM_TRACK = "sign-cam"
SEGMENT_ID_PREFIX = "seg_"

# Browser messages are a few dozen bytes; anything larger is not one of ours.
MAX_BROWSER_MESSAGE_BYTES = 4096
# Dispatch metadata from the API is {"context": "<id>"}.
MAX_DISPATCH_METADATA_BYTES = 1024

# Frames waiting for the extractor. Small on purpose: a slow extractor drops frames
# instead of building latency.
FRAME_QUEUE_SIZE = 2
# Ordered worker-to-browser events of the current and next segments (signing.started, one
# entry per sign, signing.ended). A segment holds at most a few dozen signs.
RESULT_QUEUE_SIZE = 256
# Job processes kept loaded and waiting for a room. Each holds MediaPipe and the ONNX model
# (a few hundred MB), and a conversation needs one, so a small pool covers the counters.
IDLE_JOB_PROCESSES = 2
# Shared by every room in a job process; ONNX Runtime sessions are thread-safe.
RECOGNITION_THREADS = 2

# Effective fps is measured over this window of processed frames.
FPS_WINDOW_S = 2.0
FPS_MAX_SAMPLES = 256
# Cameras that promise 30 fps deliver 29.x; this keeps the warning for real shortfalls.
FPS_TOLERANCE = 0.95
# A warning or error repeats at most this often, so a persistent fault does not flood the
# data channel.
WARNING_REPEAT_S = 10.0

MODEL_DOWNLOAD_TIMEOUT_S = 60.0
# The ONNX file and MediaPipe task are a few tens of MB; refuse anything far larger.
MAX_ARTIFACT_BYTES = 256 * 1024 * 1024
DOWNLOAD_CHUNK_BYTES = 1024 * 1024

# User-facing text of worker errors. The browser shows its own localised copy by code.
PIPELINE_FAILED_MESSAGE = "Recognition failed for this segment. Please sign again."
PIPELINE_STOPPED_MESSAGE = "Sign recognition stopped. Please use the phrase grid."


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    livekit_url: str
    livekit_api_key: SecretStr
    livekit_api_secret: SecretStr
    # Must equal the backend's LIVEKIT_AGENT_NAME, or dispatches never reach this worker.
    livekit_agent_name: str = Field(min_length=1, max_length=64, pattern=r"^[A-Za-z0-9_-]+$")

    model_base_url: HttpUrl
    # Becomes part of the download URL, so it is restricted to a safe path segment.
    model_version: str = Field(pattern=r"^[a-z0-9][a-z0-9._-]{0,47}$")
    device: Literal["cpu", "cuda"] = "cpu"
    # 15: the recogniser loses under 1 point of top-1 down to 15 fps (ai/reports/eval-2026-11-28.md,
    # robustness), while phones commonly send 17 to 25 fps, so a higher floor warns about nothing.
    min_fps: float = Field(default=15.0, gt=0, le=120)
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"

    @field_validator("livekit_url")
    @classmethod
    def _secure_livekit(cls, value: str) -> str:
        if not value.startswith("wss://"):
            raise ValueError("LIVEKIT_URL must start with wss://")
        return value

    @field_validator("model_base_url")
    @classmethod
    def _secure_models(cls, value: HttpUrl) -> HttpUrl:
        if value.scheme != "https":
            raise ValueError("MODEL_BASE_URL must be https")
        return value

    @field_validator("model_version")
    @classmethod
    def _no_dot_segments(cls, value: str) -> str:
        if ".." in value:
            raise ValueError("MODEL_VERSION must not contain '..'")
        return value

    def artifact_url(self, name: str) -> str:
        return f"{str(self.model_base_url).rstrip('/')}/{self.model_version}/{name}"


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()  # type: ignore[call-arg]
