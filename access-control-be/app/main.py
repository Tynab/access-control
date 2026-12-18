from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .api import router
from .catalog import CATALOG
from .config import CORS_ORIGINS
from .repositories import initialize_database, sync_documents


@asynccontextmanager
async def lifespan(_: FastAPI):
    initialize_database(CATALOG.get().documents)
    yield


# Keep the documents table in step when the manifest changes on disk.
CATALOG.on_reload(lambda snapshot: sync_documents(snapshot.documents))

app = FastAPI(title="Secure RAG Access Control", version="0.3.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS,
    allow_methods=["GET", "POST"],
    allow_headers=["Authorization", "Content-Type"],
)
app.include_router(router)
