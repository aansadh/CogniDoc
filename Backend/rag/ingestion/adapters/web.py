from rag.domain.models import CanonicalDocument, ContentBlock
from rag.ingestion.adapters.text import PlainTextAdapter
from web_extraction.web_scraper import WebScraper
from bs4 import BeautifulSoup


class WebPageAdapter:
    source_type = "web"

    def __init__(self, text_adapter: PlainTextAdapter | None = None):
        self.text_adapter = text_adapter or PlainTextAdapter()

    def load(self, source: str | bytes, *, document_id: str, source_name: str) -> CanonicalDocument:
        url = source.decode("utf-8") if isinstance(source, bytes) else source
        scraper = WebScraper(url)
        flattened_content = scraper.scrape()
        blocks = self._extract_blocks(scraper.html_content or "", url)
        if not blocks and flattened_content.strip():
            blocks = list(self.text_adapter.load(
                flattened_content,
                document_id=document_id,
                source_name=source_name,
            ).blocks)
        title = source_name
        if scraper.html_content:
            soup = BeautifulSoup(scraper.html_content, "html.parser")
            title = (soup.title.get_text(" ", strip=True) if soup.title else source_name)
        return CanonicalDocument(
            document_id=document_id,
            source_name=source_name,
            source_uri=url,
            source_type="web",
            blocks=tuple(blocks),
            metadata={"source_url": url, "page_title": title},
        )

    @staticmethod
    def _extract_blocks(html: str, url: str):
        if not html:
            return []
        soup = BeautifulSoup(html, "html.parser")
        for element in soup(["script", "style", "nav", "footer", "header", "aside", "noscript"]):
            element.decompose()
        root = soup.find("main") or soup.find("article") or soup.body or soup
        blocks = []
        heading_path: list[str] = []
        content_tags = {"p", "li", "pre", "blockquote", "td", "th"}
        for element in root.find_all(["h1", "h2", "h3", "h4", "h5", "h6", *content_tags]):
            text = element.get_text(" ", strip=True)
            if not text:
                continue
            if element.name.startswith("h") and element.name[1:].isdigit():
                level = int(element.name[1:])
                heading_path[:] = heading_path[:level - 1]
                heading_path.append(text)
                continue
            # Lists/tables can contain nested paragraphs. Skip a parent when it
            # would duplicate separately indexed child text.
            if element.find(["p", "li", "pre", "blockquote", "td", "th"]):
                continue
            blocks.append(ContentBlock(
                text=text,
                locator={"url": url, "anchor": element.get("id")},
                heading_path=tuple(heading_path),
                block_type=element.name,
            ))
        return blocks
