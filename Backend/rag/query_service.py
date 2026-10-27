from dataclasses import replace

from rag.domain.models import ChatTurn, QueryRequest
from rag.graph.workflow import RagQueryWorkflow
from rag.storage.conversation_repository import ConversationRepository


class RagQueryService:
    """Rehydrates bounded session history around the query graph invocation."""

    def __init__(
        self,
        workflow: RagQueryWorkflow,
        conversations: ConversationRepository,
        *,
        max_history_turns: int,
    ):
        self._workflow = workflow
        self._conversations = conversations
        self._max_history_turns = max_history_turns

    async def answer(self, request: QueryRequest):
        persisted = await self._conversations.load_recent(
            request.session_id,
            limit=self._max_history_turns,
        )
        # Caller-provided turns support clients that manage history themselves;
        # server-persisted turns are the default when the field is omitted.
        history = request.chat_history or tuple(persisted)
        enriched_request = replace(request, chat_history=tuple(history))
        await self._conversations.append(
            request.session_id,
            (ChatTurn(role="user", content=request.query),),
        )
        answer = await self._workflow.answer(enriched_request)
        await self._conversations.append(
            request.session_id,
            (ChatTurn(role="assistant", content=answer.answer),),
        )
        return answer
