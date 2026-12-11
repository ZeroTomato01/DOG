from fastapi import APIRouter

from app.api.routes import auth, events, exercises, health, medication, voice, ws_client, ws_services

api_router = APIRouter()
api_router.include_router(health.router)
api_router.include_router(events.router)
api_router.include_router(ws_services.router)
api_router.include_router(auth.router)
api_router.include_router(exercises.router)
api_router.include_router(medication.router)
api_router.include_router(ws_client.router)
api_router.include_router(voice.router)
