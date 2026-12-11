from typing import Annotated

from fastapi import APIRouter, HTTPException, Query
from sqlalchemy import select

from app.api.deps import CurrentClient, SessionDep
from app.db.models import MedicationLog, MedicationSchedule
from app.schemas.api import (MedicationLogOut, MedicationResponse, ScheduleCreate, ScheduleOut,
                             ScheduleUpdate)
from app.services.medication import AlreadyAnswered, NotFound, respond

router = APIRouter(tags=["medication"])


async def _own(session, client, schedule_id: int) -> MedicationSchedule:
    sch = await session.get(MedicationSchedule, schedule_id)
    if sch is None or sch.client_id != client.id:
        raise HTTPException(404, "Schedule not found")
    return sch


@router.get("/medication-schedules", response_model=list[ScheduleOut])
async def list_schedules(session: SessionDep, client: CurrentClient) -> list[MedicationSchedule]:
    q = (select(MedicationSchedule).where(MedicationSchedule.client_id == client.id)
         .order_by(MedicationSchedule.time_of_day, MedicationSchedule.id))
    return list((await session.scalars(q)).all())


@router.post("/medication-schedules", response_model=ScheduleOut, status_code=201)
async def create_schedule(body: ScheduleCreate, session: SessionDep, client: CurrentClient) -> MedicationSchedule:
    sch = MedicationSchedule(client_id=client.id, **body.model_dump())
    session.add(sch)
    await session.commit()
    return sch


@router.patch("/medication-schedules/{schedule_id}", response_model=ScheduleOut)
async def update_schedule(schedule_id: int, body: ScheduleUpdate, session: SessionDep,
                          client: CurrentClient) -> MedicationSchedule:
    sch = await _own(session, client, schedule_id)
    for key, value in body.model_dump(exclude_unset=True, exclude_none=True).items():
        setattr(sch, key, value)
    await session.commit()
    return sch


@router.delete("/medication-schedules/{schedule_id}", status_code=204)
async def delete_schedule(schedule_id: int, session: SessionDep, client: CurrentClient) -> None:
    await session.delete(await _own(session, client, schedule_id))  # history stays in medication_logs
    await session.commit()


@router.get("/medication-logs", response_model=list[MedicationLogOut])
async def list_logs(
    session: SessionDep,
    client: CurrentClient,
    limit: Annotated[int, Query(ge=1, le=500)] = 50,
    status: str | None = None,
) -> list[MedicationLog]:
    """Dose history, newest first."""
    q = (select(MedicationLog).where(MedicationLog.client_id == client.id)
         .order_by(MedicationLog.due_at.desc(), MedicationLog.id.desc()).limit(limit))
    if status:
        q = q.where(MedicationLog.status == status)
    return list((await session.scalars(q)).all())


@router.post("/medication-logs/{log_id}/respond", response_model=MedicationLogOut)
async def respond_to_log(log_id: int, body: MedicationResponse, session: SessionDep,
                         client: CurrentClient) -> MedicationLog:
    """Answer an alarm: taken or not_taken (also possible after it was marked missed)."""
    try:
        return await respond(session, client.id, log_id, body.status)
    except NotFound:
        raise HTTPException(404, "Dose not found") from None
    except AlreadyAnswered:
        raise HTTPException(409, "Dose was already answered") from None
