from dataclasses import dataclass
from collections.abc import Sequence

from rag.domain.models import ChatTurn, SearchHit


@dataclass(frozen=True)
class SelectedContext:
    history: tuple[ChatTurn, ...]
    hits: tuple[SearchHit, ...]
    estimated_prompt_tokens: int
    max_prompt_tokens: int
    dropped_history_turns: int
    dropped_context_chunks: int


class ContextBudgetManager:
    """Packs recent history and retrieved evidence inside a conservative token budget."""

    def __init__(
        self,
        context_window_tokens: int,
        answer_reserve_tokens: int,
        model_name: str,
        max_history_turns: int = 8,
    ):
        if context_window_tokens <= answer_reserve_tokens:
            raise ValueError("Context window must exceed the reserved answer tokens")
        self._max_prompt_tokens = context_window_tokens - answer_reserve_tokens
        self._model_name = model_name
        self._max_history_turns = max_history_turns

    def select(
        self,
        *,
        system_prompt: str,
        question: str,
        history: Sequence[ChatTurn],
        hits: Sequence[SearchHit],
    ) -> SelectedContext:
        fixed_tokens = self._count(system_prompt) + self._count(question) + 64
        selected_hits: list[SearchHit] = []
        remaining = self._max_prompt_tokens - fixed_tokens
        # Evidence for the current question has priority over conversational history.
        for hit in hits:
            evidence_header = (
                f"Source: {hit.chunk.source_name}; location: {hit.chunk.locator}; "
                f"heading: {' > '.join(hit.chunk.heading_path)}"
            )
            cost = self._count(hit.chunk.text) + self._count(evidence_header) + 50
            if cost > remaining:
                continue
            selected_hits.append(hit)
            remaining -= cost

        selected_history: list[ChatTurn] = []
        # Newest turns have priority, while output remains chronologically ordered.
        limited_history = history[-self._max_history_turns:] if self._max_history_turns > 0 else ()
        for turn in reversed(limited_history):
            cost = self._count(turn.content) + self._count(turn.role) + 8
            if cost > remaining:
                break
            selected_history.append(turn)
            remaining -= cost
        selected_history.reverse()
        estimated = self._max_prompt_tokens - remaining
        return SelectedContext(
            history=tuple(selected_history),
            hits=tuple(selected_hits),
            estimated_prompt_tokens=estimated,
            max_prompt_tokens=self._max_prompt_tokens,
            dropped_history_turns=len(history) - len(selected_history),
            dropped_context_chunks=len(hits) - len(selected_hits),
        )

    def _count(self, text: str) -> int:
        try:
            import tiktoken

            try:
                encoding = tiktoken.encoding_for_model(self._model_name)
            except KeyError:
                encoding = tiktoken.get_encoding("cl100k_base")
            return len(encoding.encode(text))
        except Exception:
            # Conservative fallback for unsupported model/tokenizer environments.
            return max(1, (len(text) + 2) // 3)
