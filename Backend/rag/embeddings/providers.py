from collections.abc import Sequence
from functools import lru_cache
from typing import TYPE_CHECKING
from urllib.parse import urlparse

if TYPE_CHECKING:
    from core.config import Settings


@lru_cache(maxsize=2)
def _sentence_transformer(model_name: str):
    from sentence_transformers import SentenceTransformer

    return SentenceTransformer(model_name)


class SentenceTransformerEmbedder:
    """Local CPU/GPU embedding adapter with E5's required text prefixes."""

    def __init__(self, model_name: str):
        self.model_name = model_name
        self._model = _sentence_transformer(model_name)
        self._dimension = int(self._model.get_sentence_embedding_dimension())
        self._profile = f"sentence-transformers:{model_name}:{self._dimension}:normalized-v1"

    @property
    def profile(self) -> str:
        return self._profile

    @property
    def dimension(self) -> int:
        return self._dimension

    def embed_documents(self, texts: Sequence[str]) -> list[list[float]]:
        prepared = [self._passage_prefix(text) for text in texts]
        vectors = self._model.encode(prepared, normalize_embeddings=True, show_progress_bar=False)
        return vectors.tolist()

    def embed_query(self, text: str) -> list[float]:
        vector = self._model.encode(self._query_prefix(text), normalize_embeddings=True, show_progress_bar=False)
        return vector.tolist()

    def _passage_prefix(self, text: str) -> str:
        if self.model_name.startswith("intfloat/e5-"):
            return f"passage: {text}"
        return text

    def _query_prefix(self, text: str) -> str:
        if self.model_name.startswith("intfloat/e5-"):
            return f"query: {text}"
        return text


class OpenAICompatibleEmbedder:
    """OpenAI API-compatible embedding adapter for swappable hosted/local APIs."""

    def __init__(
        self,
        model_name: str,
        api_key: str,
        base_url: str | None = None,
        expected_dimension: int | None = None,
    ):
        from openai import OpenAI

        self.model_name = model_name
        local_endpoint = base_url and urlparse(base_url).hostname in {"localhost", "127.0.0.1", "::1"}
        if not api_key and not local_endpoint:
            raise ValueError("An API key is required for a remote embedding endpoint")
        self._client = OpenAI(api_key=api_key or "local", base_url=base_url)
        self._dimension: int | None = expected_dimension

    @property
    def profile(self) -> str:
        dimension = self._dimension or "provider-defined"
        return f"openai-compatible:{self.model_name}:{dimension}:v1"

    @property
    def dimension(self) -> int:
        if self._dimension is None:
            raise RuntimeError("Set EMBEDDING_DIMENSION for the configured API embedding model")
        return self._dimension

    def embed_documents(self, texts: Sequence[str]) -> list[list[float]]:
        if not texts:
            return []
        response = self._client.embeddings.create(model=self.model_name, input=list(texts))
        vectors = [item.embedding for item in sorted(response.data, key=lambda item: item.index)]
        self._set_dimension(vectors)
        return vectors

    def embed_query(self, text: str) -> list[float]:
        response = self._client.embeddings.create(model=self.model_name, input=[text])
        vector = response.data[0].embedding
        self._set_dimension([vector])
        return vector

    def _set_dimension(self, vectors: Sequence[Sequence[float]]) -> None:
        dimension = len(vectors[0])
        if any(len(vector) != dimension for vector in vectors):
            raise ValueError("Embedding provider returned vectors with inconsistent dimensions")
        if self._dimension is not None and self._dimension != dimension:
            raise ValueError("Embedding provider changed vector dimension during runtime")
        self._dimension = dimension


def create_embedder(settings: "Settings"):
    provider = settings.embedding_provider.lower()
    if provider in {"huggingface", "sentence-transformers", "local"}:
        return SentenceTransformerEmbedder(settings.embedding_model)
    if provider in {"openai", "openai-compatible"}:
        return OpenAICompatibleEmbedder(
            model_name=settings.embedding_model,
            api_key=settings.embedding_api_key or settings.openai_api_key or "",
            base_url=settings.embedding_api_base_url,
            expected_dimension=settings.embedding_dimension,
        )
    raise ValueError(f"Unsupported embedding provider {settings.embedding_provider!r}")
