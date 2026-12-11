"""Medication alarm module.

Every few seconds `tick()` looks at the active schedules:
  - time reached and no dose logged today -> create a `pending` MedicationLog and push
    `medication_alarm` to that client's frontend(s);
  - pending longer than the allowed time without an answer -> `missed` and push `medication_missed`.
Schedule times are local wall-clock times (settings.timezone or the system timezone).
"""
import asyncio
import contextlib
import logging
from datetime import datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.core.config import Settings
from app.db.database import Database
from app.db.models import MedicationLog, MedicationSchedule
from app.services.frontend_hub import FrontendHub
from app.services.medication import alarm_message, missed_message

logger = logging.getLogger("dog.alarms")


class MedicationAlarmService:
    def __init__(self, db: Database, hub: FrontendHub, settings: Settings) -> None:
        self.db, self.hub = db, hub
        self.tz = ZoneInfo(settings.timezone) if settings.timezone else None
        self.interval = settings.alarm_interval_s
        self.missed_after = timedelta(minutes=settings.medication_missed_after_min)
        self._task: asyncio.Task | None = None

    def local_now(self) -> datetime:
        return datetime.now(self.tz) if self.tz else datetime.now().astimezone()

    def start(self) -> None:
        self._task = asyncio.create_task(self._run(), name="medication-alarms")

    async def stop(self) -> None:
        if self._task:
            self._task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await self._task

    async def _run(self) -> None:
        while True:
            try:
                await self.tick(self.local_now())
            except asyncio.CancelledError:
                raise
            except Exception:
                logger.exception("alarm tick failed")
            await asyncio.sleep(self.interval)

    async def tick(self, now: datetime) -> None:
        """Process one moment in time. `now` must be timezone-aware local time."""
        now_utc = now.astimezone(timezone.utc)
        today = now.date().isoformat()
        out: list[tuple[int, dict]] = []  # (client_id, message), sent after the commit

        async with self.db.sessionmaker() as s:
            done = set(await s.scalars(
                select(MedicationLog.schedule_id).where(MedicationLog.due_date == today)))
            schedules = (await s.scalars(
                select(MedicationSchedule).where(MedicationSchedule.active.is_(True)))).all()

            for sch in schedules:
                if sch.id in done:
                    continue
                hh, mm = map(int, sch.time_of_day.split(":"))
                due = datetime.combine(now.date(), time(hh, mm), tzinfo=now.tzinfo)
                if due > now or sch.created_at > due.astimezone(timezone.utc):
                    continue  # not yet due, or the schedule was created after today's time
                too_late = now - due > self.missed_after  # e.g. backend was off at that time
                log = MedicationLog(
                    client_id=sch.client_id, schedule_id=sch.id,
                    medication_name=sch.medication_name, dosage=sch.dosage,
                    due_date=today, due_at=due.astimezone(timezone.utc),
                    status="missed" if too_late else "pending",
                    alarm_sent_at=None if too_late else now_utc,
                )
                try:
                    async with s.begin_nested():  # a broken schedule must not block the others
                        s.add(log)
                        await s.flush()
                except IntegrityError:
                    logger.exception("cannot log dose for schedule %s (client %s missing?)", sch.id, sch.client_id)
                    continue
                if not too_late:
                    out.append((log.client_id, alarm_message(log)))

            expired = (await s.scalars(
                select(MedicationLog).where(MedicationLog.status == "pending",
                                            MedicationLog.alarm_sent_at <= now_utc - self.missed_after))).all()
            for log in expired:
                log.status = "missed"
                out.append((log.client_id, missed_message(log)))

            await s.commit()

        for client_id, message in out:
            await self.hub.send(client_id, message)

    async def pending_messages(self, client_id: int) -> list[dict]:
        """Unanswered alarms, sent to a frontend when it connects."""
        async with self.db.sessionmaker() as s:
            logs = (await s.scalars(
                select(MedicationLog).where(MedicationLog.client_id == client_id,
                                            MedicationLog.status == "pending")
                .order_by(MedicationLog.due_at))).all()
        return [alarm_message(log) for log in logs]
