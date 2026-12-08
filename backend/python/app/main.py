
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.router import api_router


@asynccontextmanager
async def lifespan(app: FastAPI):
    print("Starting DOG backend...")

    # Initialize application services here later.
    # Example: database, camera manager, robot manager.

    yield

    # Shut down application services here later.
    print("Stopping DOG backend...")


app = FastAPI(
    title="DOG Assistant API",
    description="Backend API for the DOG Raspberry Pi application",
    version="0.1.0",
    lifespan=lifespan
)


# Development frontend access.
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:4173",
    ],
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
        "version": "0.1.0"
    }
