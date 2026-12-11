from contextlib import asynccontextmanager
import logging

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.router import api_router
from app.core.config import get_settings
from app.db.database import Database
from app.services.alarms import MedicationAlarmService
from app.services.assistant import Conversations
from app.services.frontend_hub import FrontendHub
from app.services.nova import NovaClient
from app.services.tts_cache import TtsCache

logging.basicConfig(level=logging.INFO, format="%(levelname)s:     %(name)s: %(message)s")
settings = get_settings()
logger = logging.getLogger("dog")


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("Starting DOG backend...")

    db = Database(get_settings().database_path)
    await db.create_all()
    app.state.db = db
    logger.info("Database: %s", db.path)

    app.state.hub = FrontendHub()
    app.state.nova = NovaClient(get_settings())
    st = get_settings()
    app.state.conversations = Conversations(st.voice_history_turns, st.voice_history_chars, st.voice_history_idle_s)
    app.state.tts_cache = TtsCache(st.tts_cache_mb * 1024 * 1024)
    app.state.alarms = MedicationAlarmService(db, app.state.hub, get_settings())
    if get_settings().alarm_enabled:
        app.state.alarms.start()

    # Initialize further services here later (robot manager, ...).

    yield

    await app.state.alarms.stop()
    await app.state.nova.aclose()
    await db.dispose()
    logger.info("Stopping DOG backend...")


app = FastAPI(
    title=settings.app_name,
    description="Backend API for the DOG Raspberry Pi application",
    version=settings.version,
    debug=settings.debug,
    lifespan=lifespan,
)


# Development frontend access.
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["X-TTS-Cache"],
)


app.include_router(api_router, prefix="/api")


@app.get("/")
async def root():
    return {
        "application": "DOG Assistant",
        "status": "running",
        "version": settings.version,
    }
