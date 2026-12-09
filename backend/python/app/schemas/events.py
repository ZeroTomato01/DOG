"""Message contract between the Python backend and the C++ services.

See docs/protocol.md. Every message is a JSON text frame with this envelope:

    {"v": 1, "type": "...", "ts": <unix ms>, "seq": <int>, "source": "vision", "payload": {...}}

Services never send images; only events and health data.
"""
from enum import Enum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

PROTOCOL_VERSION = 1


class Posture(str, Enum):
    UPRIGHT = "upright"
    SITTING = "sitting"
    LYING = "lying"
    UNKNOWN = "unknown"  # person seen, but torso not clearly visible


class Envelope(BaseModel):
    model_config = ConfigDict(extra="forbid")

    v: Literal[1]
    type: str
    ts: int = Field(description="Sender clock, unix milliseconds")
    seq: int = Field(ge=0, description="Per-connection counter, starts at 0")
    source: str
    payload: dict


class _Payload(BaseModel):
    model_config = ConfigDict(extra="ignore")  # tolerate newer fields from services


class CameraInfo(_Payload):
    device: str
    width: int
    height: int


class Hello(_Payload):
    service: str
    version: str
    protocol: int
    camera: CameraInfo | None = None


class Heartbeat(_Payload):
    state: Literal["ok", "degraded", "error"]
    camera_state: Literal["streaming", "disconnected"] | None = None
    camera_fps: float = 0.0
    inference_fps: float = 0.0
    message: str = ""


class PersonPresent(_Payload):
    present: bool


class PostureChanged(_Payload):
    posture: Posture
    previous: Posture
    confidence: float = Field(ge=0, le=1)
    # Angle of the shoulder-hip line from vertical, degrees (0 = upright, 90 = horizontal).
    torso_angle: float | None = None


class Fault(_Payload):
    code: str
    message: str


PAYLOAD_MODELS: dict[str, type[_Payload]] = {
    "hello": Hello,
    "heartbeat": Heartbeat,
    "person_present": PersonPresent,
    "posture_changed": PostureChanged,
    "fault": Fault,
}
