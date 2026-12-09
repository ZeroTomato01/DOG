from contextlib import asynccontextmanager
import logging

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.router import api_router
from app.core.config import get_settings

settings = get_settings()
logger = logging.getLogger("dog")


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("Starting DOG backend...")

    # Initialize application services here later.
    # Example: database, camera manager, robot manager.

    yield

    # Shut down application services here later.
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
)


app.include_router(api_router, prefix="/api")


@app.get("/")
async def root():
    return {
        "application": "DOG Assistant",
        "status": "running",
        "version": settings.version,
    }
