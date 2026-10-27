from collections.abc import Iterable

from rag.domain.ports import SourceAdapter


class SourceAdapterRegistry:
    """Dispatches ingestion to a registered format adapter."""

    def __init__(self, adapters: Iterable[SourceAdapter]):
        self._adapters = {adapter.source_type: adapter for adapter in adapters}

    def get(self, source_type: str) -> SourceAdapter:
        try:
            return self._adapters[source_type]
        except KeyError as exc:
            supported = ", ".join(sorted(self._adapters))
            raise ValueError(f"Unsupported source type {source_type!r}; registered types: {supported}") from exc
