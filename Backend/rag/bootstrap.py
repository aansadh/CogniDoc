from core.config import Settings
from rag.embeddings.providers import create_embedder
from rag.generation.answer import GroundedAnswerGenerator
from rag.generation.provider import OpenAICompatibleChatModel
from rag.ingestion.adapters.pdf import PdfSourceAdapter
from rag.ingestion.adapters.registry import SourceAdapterRegistry
from rag.ingestion.adapters.text import PlainTextAdapter
from rag.ingestion.adapters.web import WebPageAdapter
from rag.ingestion.chunking import StructureAwareChunker
from rag.ingestion.service import IngestionService
from rag.retrieval.context import ContextBudgetManager
from rag.retrieval.hybrid import HybridRetriever
from rag.retrieval.postgres_repository import PostgresChunkRepository
from rag.retrieval.reranker import CrossEncoderReranker
from rag.graph.workflow import RagQueryWorkflow
from rag.storage.postgres import PostgresDatabase
from rag.storage.conversation_repository import ConversationRepository
from rag.query_service import RagQueryService


class RagApplication:
    """Owns the configured RAG services and their shared lifecycle."""

    def __init__(self, settings: Settings):
        if not settings.rag_postgres_dsn:
            raise ValueError("RAG_POSTGRES_DSN must point to the Docker PostgreSQL service")
        self.database = PostgresDatabase(
            settings.rag_postgres_dsn,
            min_size=settings.rag_postgres_pool_min_size,
            max_size=settings.rag_postgres_pool_max_size,
        )
        self.repository = PostgresChunkRepository(self.database.pool)
        self.conversations = ConversationRepository(self.database.pool)
        self.embedder = create_embedder(settings)
        if settings.embedding_dimension and self.embedder.dimension != settings.embedding_dimension:
            raise ValueError(
                f"Configured embedding dimension {settings.embedding_dimension} does not match "
                f"model output dimension {self.embedder.dimension}"
            )
        self.ingestion = IngestionService(
            adapters=SourceAdapterRegistry((PdfSourceAdapter(), PlainTextAdapter(), WebPageAdapter())),
            chunker=StructureAwareChunker(settings.rag_chunk_max_chars, settings.rag_chunk_overlap_chars),
            embedder=self.embedder,
            repository=self.repository,
            conversation_repository=self.conversations,
        )
        self.query = self._create_query_workflow(settings)

    async def start(self) -> None:
        await self.database.start()
        await self.database.ensure_embedding_profile(self.embedder.profile)

    async def close(self) -> None:
        await self.chat_model.close()
        await self.database.close()

    def _create_query_workflow(self, settings: Settings):
        self.chat_model = OpenAICompatibleChatModel(
            api_url=settings.hf_inference_api_url or "",
            api_key=settings.huggingface_api_key or "",
            model_name=settings.hf_chat_model,
            timeout_seconds=settings.hf_inference_timeout_seconds,
        )
        context_budget = ContextBudgetManager(
            context_window_tokens=settings.rag_context_window_tokens,
            answer_reserve_tokens=settings.rag_answer_reserve_tokens,
            model_name=settings.hf_chat_model,
            max_history_turns=settings.rag_history_max_turns,
        )
        retriever = HybridRetriever(
            self.repository,
            self.embedder,
            dense_candidate_k=settings.rag_dense_candidate_k,
            bm25_candidate_k=settings.rag_bm25_candidate_k,
            rrf_constant=settings.rag_rrf_constant,
        )
        reranker = (
            CrossEncoderReranker(settings.rag_reranker_model, settings.rag_reranker_batch_size)
            if settings.rag_reranker_enabled
            else None
        )
        workflow = RagQueryWorkflow(
            retriever,
            GroundedAnswerGenerator(self.chat_model, context_budget),
            reranker,
            candidate_k=max(settings.rag_dense_candidate_k, settings.rag_bm25_candidate_k),
            final_k=settings.rag_final_k,
        )
        return RagQueryService(
            workflow,
            self.conversations,
            max_history_turns=settings.rag_history_max_turns,
        )
