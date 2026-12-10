from contextlib import asynccontextmanager

import uvicorn
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session

import modules.models  # noqa: F401  registers all tables
from api.v1.router import v1_router
from core.config import settings
from core.database import engine
from modules.role.crud import sync_permissions


@asynccontextmanager
async def lifespan(app: FastAPI):
    with Session(engine) as session:
        sync_permissions(session)
    yield


app = FastAPI(
    lifespan=lifespan,
    title="SellOps API",
    description="Multi-tenant inventory, order and delivery management",
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.exception_handler(IntegrityError)
def integrity_error(request: Request, exc: IntegrityError):
    # two requests creating the same unique value at once
    return JSONResponse(status_code=409, content={"detail": "This record already exists"})


@app.get("/health_check")
def health_check():
    return {"status": "ok"}


app.include_router(v1_router)


if __name__ == "__main__":
    uvicorn.run("app:app", host="0.0.0.0", port=8000, reload=True)
