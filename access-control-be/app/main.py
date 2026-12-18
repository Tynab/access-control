from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .api import router
from .catalog import DOCUMENTS
from .config import CORS_ORIGINS
from .repositories import initialize_database


@asynccontextmanager
async def lifespan(_: FastAPI):
    initialize_database(DOCUMENTS)
    yield


app = FastAPI(title="Secure RAG Access Control", version="0.2.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS,
    allow_methods=["GET", "POST"],
    allow_headers=["Authorization", "Content-Type"],
)
app.include_router(router)
