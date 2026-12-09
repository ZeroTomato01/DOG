from fastapi import APIRouter

from app.api.routes import health, ws_services

api_router = APIRouter()
api_router.include_router(health.router)
api_router.include_router(ws_services.router)
