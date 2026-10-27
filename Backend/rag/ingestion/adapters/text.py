import re
from pathlib import Path

from rag.domain.models import CanonicalDocument, ContentBlock


class PlainTextAdapter:
    source_type = "text"
    _heading = re.compile(r"^\s{0,3}(#{1,6})\s+(.+?)\s*#*\s*$")

    def load(self, source: str | bytes, *, document_id: str, source_name: str) -> CanonicalDocument:
        text = source.decode("utf-8", errors="replace") if isinstance(source, bytes) else source
        blocks: list[ContentBlock] = []
        heading_path: list[str] = []
        paragraph_lines: list[str] = []

        def flush() -> None:
            paragraph = "\n".join(paragraph_lines).strip()
            if paragraph:
                blocks.append(ContentBlock(
                    text=paragraph,
                    locator={"line_start": max(1, line_number - len(paragraph_lines))},
                    heading_path=tuple(heading_path),
                ))
            paragraph_lines.clear()

        line_number = 0
        for line_number, line in enumerate(text.splitlines(), start=1):
            match = self._heading.match(line)
            if match:
                flush()
                level = len(match.group(1))
                heading_path[:] = heading_path[:level - 1]
                heading_path.append(match.group(2).strip())
            elif line.strip():
                paragraph_lines.append(line.rstrip())
            else:
                flush()
        flush()
        if not blocks and text.strip():
            blocks.append(ContentBlock(text=text.strip(), locator={"line_start": 1}))
        return CanonicalDocument(
            document_id=document_id,
            source_name=source_name,
            source_uri=f"text://{Path(source_name).name}",
            source_type="text",
            blocks=tuple(blocks),
        )
