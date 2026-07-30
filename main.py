from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException


@asynccontextmanager
async def lifespan(_: FastAPI):
    yield


app = FastAPI(
    title="FlyRank PDF Report Generator",
    version="1.0.0",
    description="Generate SQL-backed PDF reports through a background worker.",
    lifespan=lifespan,
)


@app.get("/")
def root() -> dict[str, str]:
    return {
        "name": "FlyRank PDF Report Generator",
        "docs": "/docs",
        "health": "/health",
    }


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}
