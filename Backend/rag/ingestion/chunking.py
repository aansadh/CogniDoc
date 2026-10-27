import hashlib
import re

from rag.domain.models import CanonicalDocument, Chunk, ContentBlock


class StructureAwareChunker:
    """Build chunks along paragraph/heading boundaries with stable identities."""

    _paragraph_break = re.compile(r"\n\s*\n+")

    def __init__(self, max_chars: int = 1200, overlap_chars: int = 120):
        if max_chars < 1 or overlap_chars < 0 or overlap_chars >= max_chars:
            raise ValueError("Require max_chars > overlap_chars >= 0")
        self.max_chars = max_chars
        self.overlap_chars = overlap_chars

    def chunk(
        self,
        document: CanonicalDocument,
        *,
        session_id: str,
        file_id: str,
    ) -> list[Chunk]:
        pieces: list[tuple[str, ContentBlock]] = []
        for block in document.blocks:
            for paragraph in self._split_block(block):
                pieces.extend(self._bounded_pieces(paragraph, block))

        chunks: list[Chunk] = []
        current_text: list[str] = []
        current_blocks: list[ContentBlock] = []
        current_size = 0
        overlap_only = False

        def flush() -> None:
            nonlocal current_text, current_blocks, current_size, overlap_only
            if not current_text or overlap_only:
                return
            ordinal = len(chunks)
            text = "\n\n".join(current_text).strip()
            source_locations = [block.locator for block in current_blocks]
            heading_path = current_blocks[0].heading_path
            stable_source = "|".join((document.document_id, text, repr(source_locations), "/".join(heading_path)))
            chunk_id = hashlib.sha256(stable_source.encode("utf-8")).hexdigest()
            chunks.append(Chunk(
                chunk_id=chunk_id,
                document_id=document.document_id,
                session_id=session_id,
                file_id=file_id,
                source_name=document.source_name,
                source_uri=document.source_uri,
                source_type=document.source_type,
                text=text,
                heading_path=heading_path,
                locator={"segments": source_locations},
                ordinal=ordinal,
                metadata=document.metadata,
            ))
            if self.overlap_chars:
                overlap = text[-self.overlap_chars:].lstrip()
                current_text = [overlap] if overlap else []
                current_blocks = [current_blocks[-1]] if overlap and current_blocks else []
                current_size = len(overlap)
                overlap_only = bool(overlap)
            else:
                current_text, current_blocks, current_size = [], [], 0
                overlap_only = False

        for text, block in pieces:
            separator_size = 2 if current_text else 0
            if current_size + separator_size + len(text) > self.max_chars and current_text:
                flush()
                if current_size + (2 if current_text else 0) + len(text) > self.max_chars:
                    current_text, current_blocks, current_size = [], [], 0
                    overlap_only = False
                separator_size = 2 if current_text else 0
            current_text.append(text)
            current_blocks.append(block)
            current_size += separator_size + len(text)
            overlap_only = False
        flush()
        return chunks

    def _split_block(self, block: ContentBlock) -> list[str]:
        text = block.text.strip()
        return [part.strip() for part in self._paragraph_break.split(text) if part.strip()]

    def _bounded_pieces(self, paragraph: str, block: ContentBlock) -> list[tuple[str, ContentBlock]]:
        if len(paragraph) <= self.max_chars:
            return [(paragraph, block)]
        pieces: list[tuple[str, ContentBlock]] = []
        remaining = paragraph
        while len(remaining) > self.max_chars:
            boundary = remaining.rfind(" ", 0, self.max_chars + 1)
            if boundary < self.max_chars // 2:
                boundary = self.max_chars
            pieces.append((remaining[:boundary].strip(), block))
            remaining = remaining[boundary:].lstrip()
        if remaining:
            pieces.append((remaining, block))
        return pieces
