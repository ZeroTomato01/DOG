import secrets
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError

from app.api.deps import CurrentClient, SessionDep
from app.db.models import AuthSession, Client
from app.schemas.api import ClientOut, LoginOut, NameIn

router = APIRouter(tags=["auth"])
_bearer = HTTPBearer(auto_error=False)


@router.post("/clients", response_model=ClientOut, status_code=201)
async def create_client(body: NameIn, session: SessionDep) -> Client:
    """Create a profile. Names must be unique (case-insensitive)."""
    client = Client(name=body.name, name_key=body.name.casefold())
    session.add(client)
    try:
        await session.commit()
    except IntegrityError:
        await session.rollback()
        raise HTTPException(409, "A client with this name already exists") from None
    return client


@router.post("/auth/login", response_model=LoginOut)
async def login(body: NameIn, session: SessionDep) -> dict:
    """Prototype login: name only, no password."""
    client = await session.scalar(select(Client).where(Client.name_key == body.name.casefold()))
    if client is None:
        raise HTTPException(404, "Unknown client")
    token = secrets.token_urlsafe(32)
    session.add(AuthSession(token=token, client_id=client.id))
    await session.commit()
    return {"token": token, "client": client}


@router.post("/auth/logout", status_code=204)
async def logout(
    request: Request,
    session: SessionDep,
    client: CurrentClient,
    creds: Annotated[HTTPAuthorizationCredentials, Depends(_bearer)],
) -> None:
    await session.execute(delete(AuthSession).where(AuthSession.token == creds.credentials))
    await session.commit()
    request.app.state.conversations.clear(client.id)


@router.get("/me", response_model=ClientOut)
async def me(client: CurrentClient) -> Client:
    return client
