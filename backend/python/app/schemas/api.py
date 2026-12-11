"""Request/response models of the REST API."""
from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

HHMM = Annotated[str, StringConstraints(pattern=r"^([01]\d|2[0-3]):[0-5]\d$")]
PersonName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=50)]
ItemName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]


class _Out(BaseModel):
    model_config = ConfigDict(from_attributes=True)


# --- clients / auth ---
class NameIn(BaseModel):
    name: PersonName


class ClientOut(_Out):
    id: int
    name: str
    created_at: datetime


class LoginOut(BaseModel):
    token: str
    client: ClientOut


# --- exercises ---
class ExerciseCreate(BaseModel):
    name: ItemName
    instructions: str = Field("", max_length=1000)
    repetitions: int = Field(10, ge=1, le=1000)
    time_of_day: HHMM | None = None


class ExerciseUpdate(BaseModel):
    name: ItemName | None = None
    instructions: str | None = Field(None, max_length=1000)
    repetitions: int | None = Field(None, ge=1, le=1000)
    time_of_day: HHMM | None = None  # explicit null clears it


class ExerciseOut(_Out):
    id: int
    name: str
    instructions: str
    repetitions: int
    time_of_day: str | None


# --- medication ---
class ScheduleCreate(BaseModel):
    medication_name: ItemName
    dosage: str = Field("", max_length=100)
    time_of_day: HHMM
    active: bool = True


class ScheduleUpdate(BaseModel):
    medication_name: ItemName | None = None
    dosage: str | None = Field(None, max_length=100)
    time_of_day: HHMM | None = None
    active: bool | None = None


class ScheduleOut(_Out):
    id: int
    medication_name: str
    dosage: str
    time_of_day: str
    active: bool


class MedicationLogOut(_Out):
    id: int
    schedule_id: int | None
    medication_name: str
    dosage: str
    due_date: str
    due_at: datetime
    status: Literal["pending", "taken", "not_taken", "missed"]
    alarm_sent_at: datetime | None
    responded_at: datetime | None


class MedicationResponse(BaseModel):
    status: Literal["taken", "not_taken"]


# --- voice ---
class VoiceCommandOut(BaseModel):
    text: str  # what Nova heard
    intent: Literal["taken", "not_taken"] | None
    applied: bool  # True if the dose was updated
    reason: Literal["no_speech", "not_understood", "no_pending_dose", "already_answered"] | None = None
    log: MedicationLogOut | None = None


class VoiceAssistantOut(BaseModel):
    text: str    # what Nova heard
    reply: str   # what the assistant answers
    reason: Literal["no_speech"] | None = None


class SpeakIn(BaseModel):
    text: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1000)]
