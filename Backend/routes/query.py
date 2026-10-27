"""Endpoints for querying session-scoped document content."""
import logging

from fastapi import APIRouter, Depends, HTTPException

from core.dependencies import get_rag_query, validate_session
from models.models import QueryModel
from rag.domain.models import ChatTurn, QueryRequest
from utils.logger import log_duration

router = APIRouter()
logger = logging.getLogger(__name__)


@router.post("/askQuery")
@log_duration
async def ask_query_endpoint(
    query: QueryModel,
    session_id: str = Depends(validate_session),
    rag_query=Depends(get_rag_query),
):
    logger.debug("Processing query for session_id=%s", session_id)
    request = QueryRequest(
        query=query.query,
        session_id=session_id,
        chat_history=tuple(ChatTurn(role=turn.role, content=turn.content) for turn in query.chat_history),
    )
    try:
        answer = await rag_query.answer(request)
    except Exception as exc:
        logger.error("Failed to process query: %s", exc, exc_info=True)
        raise HTTPException(status_code=500, detail="Failed to process query.") from exc

    citations = [
        {
            "citation_id": f"S{index}",
            "file_id": citation.file_id,
            "file_name": citation.source_name,
            "page": (citation.locator.get("segments") or [{}])[0].get("page", "N/A"),
            "chunk_index": citation.chunk_index,
            "chunk_id": citation.chunk_id,
            "quote": citation.quote,
            "source_uri": citation.source_uri,
            "heading_path": list(citation.heading_path),
        }
        for index, citation in enumerate(answer.citations, start=1)
    ]
    return {
        "response": answer.answer,
        "sources": list(dict.fromkeys(citation["file_name"] for citation in citations)),
        "citations": citations,
        "insufficient_evidence": answer.insufficient_evidence,
        "context_usage": answer.trace,
    }
