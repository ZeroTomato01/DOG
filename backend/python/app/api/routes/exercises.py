from fastapi import APIRouter, HTTPException
from sqlalchemy import select

from app.api.deps import CurrentClient, SessionDep
from app.db.models import Exercise
from app.schemas.api import ExerciseCreate, ExerciseOut, ExerciseUpdate

router = APIRouter(prefix="/exercises", tags=["exercises"])


async def _own(session, client, exercise_id: int) -> Exercise:
    ex = await session.get(Exercise, exercise_id)
    if ex is None or ex.client_id != client.id:
        raise HTTPException(404, "Exercise not found")
    return ex


@router.get("", response_model=list[ExerciseOut])
async def list_exercises(session: SessionDep, client: CurrentClient) -> list[Exercise]:
    q = select(Exercise).where(Exercise.client_id == client.id).order_by(Exercise.time_of_day, Exercise.id)
    return list((await session.scalars(q)).all())


@router.post("", response_model=ExerciseOut, status_code=201)
async def create_exercise(body: ExerciseCreate, session: SessionDep, client: CurrentClient) -> Exercise:
    ex = Exercise(client_id=client.id, **body.model_dump())
    session.add(ex)
    await session.commit()
    return ex


@router.patch("/{exercise_id}", response_model=ExerciseOut)
async def update_exercise(exercise_id: int, body: ExerciseUpdate, session: SessionDep, client: CurrentClient) -> Exercise:
    ex = await _own(session, client, exercise_id)
    for key, value in body.model_dump(exclude_unset=True).items():
        if value is None and key != "time_of_day":
            continue  # only the optional time can be cleared
        setattr(ex, key, value)
    await session.commit()
    return ex


@router.delete("/{exercise_id}", status_code=204)
async def delete_exercise(exercise_id: int, session: SessionDep, client: CurrentClient) -> None:
    await session.delete(await _own(session, client, exercise_id))
    await session.commit()
