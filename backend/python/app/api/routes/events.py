from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, ConfigDict
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.database import get_session
from app.db.models import Event

router = APIRouter(tags=["events"])


class EventOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    ts: int
    source: str
    type: str
    payload: dict
    received_at: datetime


@router.get("/events", response_model=list[EventOut])
async def list_events(
    session: Annotated[AsyncSession, Depends(get_session)],
    limit: Annotated[int, Query(ge=1, le=500)] = 50,
    type: str | None = None,
    source: str | None = None,
) -> list[Event]:
    """Stored service events, newest first."""
    q = select(Event).order_by(Event.ts.desc(), Event.id.desc()).limit(limit)
    if type:
        q = q.where(Event.type == type)
    if source:
        q = q.where(Event.source == source)
    return list((await session.scalars(q)).all())
