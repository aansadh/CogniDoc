from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Literal


SourceType = Literal["pdf", "text", "web", "docx", "pptx", "database", "audio"]


@dataclass(frozen=True)
class ContentBlock:
    """A normalized section of source content with its original location."""

    text: str
    locator: dict[str, Any]
    heading_path: tuple[str, ...] = ()
    block_type: str = "paragraph"


@dataclass(frozen=True)
class CanonicalDocument:
    """Source-independent representation returned by every ingestion adapter."""

    document_id: str
    source_name: str
    source_uri: str
    source_type: SourceType
    blocks: tuple[ContentBlock, ...]
    ingested_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class Chunk:
    """A stable, citeable retrieval unit derived from canonical content."""

    chunk_id: str
    document_id: str
    session_id: str
    file_id: str
    source_name: str
    source_uri: str
    source_type: SourceType
    text: str
    heading_path: tuple[str, ...]
    locator: dict[str, Any]
    ordinal: int
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class SearchHit:
    chunk: Chunk
    channel: Literal["dense", "bm25", "fused", "reranked"]
    rank: int
    score: float
    channel_ranks: dict[str, int] = field(default_factory=dict)


@dataclass(frozen=True)
class ChatTurn:
    role: Literal["user", "assistant"]
    content: str


@dataclass(frozen=True)
class Citation:
    chunk_id: str
    file_id: str
    chunk_index: int
    source_name: str
    source_uri: str
    locator: dict[str, Any]
    heading_path: tuple[str, ...] = ()
    quote: str = ""


@dataclass(frozen=True)
class Answer:
    answer: str
    citations: tuple[Citation, ...]
    insufficient_evidence: bool
    trace: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class QueryRequest:
    query: str
    session_id: str
    chat_history: tuple[ChatTurn, ...] = ()

