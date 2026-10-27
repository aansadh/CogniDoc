from pathlib import Path

import fitz

from rag.domain.models import CanonicalDocument, ContentBlock


class PdfSourceAdapter:
    source_type = "pdf"

    def load(self, source: str | bytes, *, document_id: str, source_name: str) -> CanonicalDocument:
        if isinstance(source, bytes):
            pdf = fitz.open(stream=source, filetype="pdf")
        else:
            pdf = fitz.open(source)
        blocks: list[ContentBlock] = []
        heading_path: list[str] = []
        page_count = pdf.page_count
        try:
            for page_number, page in enumerate(pdf, start=1):
                page_blocks = page.get_text("dict").get("blocks", [])
                text_blocks = [block for block in page_blocks if block.get("type") == 0]
                sizes = [
                    span.get("size", 0.0)
                    for block in text_blocks
                    for line in block.get("lines", [])
                    for span in line.get("spans", [])
                    if span.get("text", "").strip()
                ]
                median_size = sorted(sizes)[len(sizes) // 2] if sizes else 0.0
                for block in text_blocks:
                    lines = [
                        "".join(span.get("text", "") for span in line.get("spans", [])).strip()
                        for line in block.get("lines", [])
                    ]
                    text = "\n".join(line for line in lines if line).strip()
                    if not text:
                        continue
                    spans = [span for line in block.get("lines", []) for span in line.get("spans", [])]
                    max_size = max((span.get("size", 0.0) for span in spans), default=0.0)
                    is_bold = any("bold" in span.get("font", "").lower() for span in spans)
                    is_heading = len(text) <= 180 and (is_bold or (median_size and max_size >= median_size * 1.2))
                    if is_heading:
                        heading_path[:] = heading_path[-1:]
                        heading_path.append(text)
                    else:
                        blocks.append(ContentBlock(
                            text=text,
                            locator={"page": page_number, "bbox": block.get("bbox")},
                            heading_path=tuple(heading_path),
                        ))
        finally:
            pdf.close()
        return CanonicalDocument(
            document_id=document_id,
            source_name=source_name,
            source_uri=f"file://{Path(source_name).name}",
            source_type="pdf",
            blocks=tuple(blocks),
            metadata={"page_count": page_count},
        )
