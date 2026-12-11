from datetime import datetime

from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import MedicationLog, utcnow


class NotFound(Exception):
    pass


class AlreadyAnswered(Exception):
    pass


def alarm_message(log: MedicationLog) -> dict:
    """What the frontend receives when a dose is due."""
    return {
        "type": "medication_alarm",
        "payload": {
            "log_id": log.id,
            "schedule_id": log.schedule_id,
            "medication_name": log.medication_name,
            "dosage": log.dosage,
            "due_at": log.due_at.isoformat(),
        },
    }


def missed_message(log: MedicationLog) -> dict:
    return {"type": "medication_missed",
            "payload": {"log_id": log.id, "medication_name": log.medication_name}}


async def respond(session: AsyncSession, client_id: int, log_id: int, status: str,
                  now: datetime | None = None) -> MedicationLog:
    """Record the client's answer. A dose already marked `missed` can still be answered late."""
    log = await session.get(MedicationLog, log_id)
    if log is None or log.client_id != client_id:
        raise NotFound
    if log.status in ("taken", "not_taken"):
        raise AlreadyAnswered
    log.status = status
    log.responded_at = now or utcnow()
    await session.commit()
    return log
