from typing import Annotated

from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.database import get_session
from app.db.models import AuthSession, Client

SessionDep = Annotated[AsyncSession, Depends(get_session)]
_bearer = HTTPBearer(auto_error=False)


async def client_for_token(session: AsyncSession, token: str | None) -> Client | None:
    if not token:
        return None
    return await session.scalar(
        select(Client).join(AuthSession, AuthSession.client_id == Client.id).where(AuthSession.token == token)
    )


async def current_client(
    creds: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)], session: SessionDep
) -> Client:
    client = await client_for_token(session, creds.credentials if creds else None)
    if client is None:
        raise HTTPException(401, "Not logged in", headers={"WWW-Authenticate": "Bearer"})
    return client


CurrentClient = Annotated[Client, Depends(current_client)]
