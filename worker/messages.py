"""Data-channel messages, exactly as WorkerMessage and BrowserMessage in contracts/openapi.json."""

from __future__ import annotations

import json
import logging
import re
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter, ValidationError

from worker.config import MAX_BROWSER_MESSAGE_BYTES, PROTOCOL_VERSION

logger = logging.getLogger("ishara.worker")

GlossId = Annotated[str, Field(pattern=r"^[a-z0-9_]{1,48}$")]
ContextId = Annotated[str, Field(pattern=r"^[a-z][a-z_]{1,31}$")]
Seconds = Annotated[float, Field(ge=0)]
Probability = Annotated[float, Field(ge=0, le=1)]
SegmentId = Annotated[str, Field(max_length=32)]
ModelVersion = Annotated[str, Field(max_length=48)]
Gloss = Annotated[str, Field(max_length=64)]

# Message types are echoed into logs only when they look like one of ours, so a hostile
# payload cannot forge log lines.
_LOGGABLE_TYPE = re.compile(r"^[a-z][a-z._]{0,31}$")


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class Alternative(_Strict):
    gloss: Gloss
    gloss_id: GlossId
    p: Probability


class RecognizedSign(_Strict):
    index: Annotated[int, Field(ge=0)]
    gloss: Gloss
    gloss_id: GlossId
    start_s: Seconds
    end_s: Seconds
    confidence: Probability
    uncertain: bool
    alternatives: Annotated[list[Alternative], Field(max_length=3)]


class RemovedSpan(_Strict):
    start_s: Seconds
    end_s: Seconds
    reason: Literal["false_start", "repetition", "no_sign"]


class Pause(_Strict):
    start_s: Seconds
    end_s: Seconds


class Recognition(_Strict):
    segment_id: SegmentId
    duration_s: Annotated[float, Field(ge=0, le=40)]
    model_version: ModelVersion
    signs: Annotated[list[RecognizedSign], Field(max_length=200)]
    removed: Annotated[list[RemovedSpan], Field(max_length=200)]
    pauses: Annotated[list[Pause], Field(max_length=200)]


class SegmentEvent(_Strict):
    segment_id: SegmentId
    t: Seconds


class WorkerReadyData(_Strict):
    model_version: ModelVersion


class QualityWarningData(_Strict):
    reason: Literal["low_fps", "no_person", "hands_out_of_frame", "too_dark"]
    measured_fps: Annotated[float, Field(ge=0)] | None = None


class WorkerErrorData(_Strict):
    code: Literal["MODEL_LOAD_FAILED", "PIPELINE_FAILED", "INTERNAL_ERROR"]
    message: Annotated[str, Field(max_length=300)]


class _Envelope(_Strict):
    v: Literal[1] = PROTOCOL_VERSION


class WorkerReady(_Envelope):
    type: Literal["worker.ready"] = "worker.ready"
    data: WorkerReadyData


class SigningStarted(_Envelope):
    type: Literal["signing.started"] = "signing.started"
    data: SegmentEvent


class SigningEnded(_Envelope):
    type: Literal["signing.ended"] = "signing.ended"
    data: SegmentEvent


class RecognitionPartial(_Envelope):
    type: Literal["recognition.partial"] = "recognition.partial"
    data: Recognition


class RecognitionFinal(_Envelope):
    type: Literal["recognition.final"] = "recognition.final"
    data: Recognition


class QualityWarning(_Envelope):
    type: Literal["quality.warning"] = "quality.warning"
    data: QualityWarningData


class WorkerError(_Envelope):
    type: Literal["error"] = "error"
    data: WorkerErrorData


WorkerMessage = Annotated[
    WorkerReady
    | SigningStarted
    | SigningEnded
    | RecognitionPartial
    | RecognitionFinal
    | QualityWarning
    | WorkerError,
    Field(discriminator="type"),
]


class ControlResetData(_Strict):
    pass


class ControlContextData(_Strict):
    context: ContextId


class ControlReset(_Envelope):
    type: Literal["control.reset"] = "control.reset"
    data: ControlResetData


class ControlContext(_Envelope):
    type: Literal["control.context"] = "control.context"
    data: ControlContextData


BrowserMessage = Annotated[ControlReset | ControlContext, Field(discriminator="type")]

WORKER_MESSAGE = TypeAdapter(WorkerMessage)
BROWSER_MESSAGE = TypeAdapter(BrowserMessage)


class DispatchMetadata(_Strict):
    """What the API attaches to the agent dispatch (backend/app/services/livekit.py)."""

    context: ContextId


def encode(message: WorkerMessage) -> bytes:
    # measured_fps is the only optional field and the contract has no null for it.
    return message.model_dump_json(exclude_none=True).encode("utf-8")


def _loggable_type(value: object) -> str:
    return value if isinstance(value, str) and _LOGGABLE_TYPE.match(value) else "<invalid>"


def _is_control(kind: object) -> bool:
    return isinstance(kind, str) and kind.startswith("control.")


def parse_browser_message(payload: bytes) -> ControlReset | ControlContext | None:
    """A validated control.* message, or None for anything else (ignored, logged by type only)."""
    if len(payload) > MAX_BROWSER_MESSAGE_BYTES:
        logger.info("browser_message_ignored", extra={"reason": "too_large"})
        return None
    try:
        raw = json.loads(payload)
    except (UnicodeDecodeError, ValueError):
        logger.info("browser_message_ignored", extra={"reason": "not_json"})
        return None
    if not isinstance(raw, dict):
        logger.info("browser_message_ignored", extra={"reason": "not_object"})
        return None
    kind = raw.get("type")
    version = raw.get("v")
    # JSON true equals 1 in Python, so the type is checked too.
    if type(version) is not int or version != PROTOCOL_VERSION or not _is_control(kind):
        logger.info(
            "browser_message_ignored", extra={"reason": "unsupported", "type": _loggable_type(kind)}
        )
        return None
    try:
        return BROWSER_MESSAGE.validate_python(raw)
    except ValidationError:
        logger.info(
            "browser_message_ignored", extra={"reason": "invalid", "type": _loggable_type(kind)}
        )
        return None
