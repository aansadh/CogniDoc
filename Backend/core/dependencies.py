"""FastAPI dependency providers and application lifecycle helpers."""
import logging
from typing import Optional

from fastapi import Depends, FastAPI, Header, HTTPException, Request
from fastapi.security import HTTPBearer
from pymongo import AsyncMongoClient

from core.config import settings
from rag.bootstrap import RagApplication
from services.file_services import FileServices
from services.session_services import SessionServices
from utils.logger import log_duration

logger = logging.getLogger(__name__)


async def init_rag_async(app: FastAPI) -> None:
    app.state.rag = RagApplication(settings)
    await app.state.rag.start()
    logger.info("PostgreSQL-backed RAG services initialized.")


@log_duration
async def init_mongodb_async(app: FastAPI) -> None:
    app.state.mongo_client = AsyncMongoClient(settings.mongodb_uri)
    app.state.db = app.state.mongo_client[settings.mongodb_db]
    logger.info("Connected to MongoDB database %s", settings.mongodb_db)


def get_db(request: Request):
    db = getattr(request.app.state, "db", None)
    if db is None:
        raise RuntimeError("MongoDB connection is not initialized")
    return db


def get_rag_application(request: Request) -> RagApplication:
    rag = getattr(request.app.state, "rag", None)
    if rag is None:
        raise RuntimeError("RAG application is not initialized")
    return rag


async def validate_session(request: Request) -> str:
    session_id = getattr(request.state, "session_id", None)
    if not session_id:
        raise HTTPException(status_code=401, detail="Valid Session ID is required")
    return session_id


bearer_scheme = HTTPBearer(auto_error=False)


async def get_session_id_header(
    session_id: Optional[str] = Header(None, alias="Session-ID", description="Your unique session identifier"),
):
    return session_id


async def get_user_id(request: Request) -> str:
    user_id = getattr(request.state, "user_id", None)
    if user_id is None:
        raise HTTPException(status_code=401, detail="User ID is not set in the request state.")
    return user_id


async def get_file_services(request: Request, db=Depends(get_db)) -> FileServices:
    if not hasattr(request.state, "file_services"):
        request.state.file_services = FileServices(ingestion=get_rag_application(request).ingestion, db=db)
    return request.state.file_services


async def get_session_services(request: Request, db=Depends(get_db)) -> SessionServices:
    if not hasattr(request.state, "session_services"):
        request.state.session_services = SessionServices(ingestion=get_rag_application(request).ingestion, db=db)
    return request.state.session_services


async def get_rag_query(request: Request):
    return get_rag_application(request).query
