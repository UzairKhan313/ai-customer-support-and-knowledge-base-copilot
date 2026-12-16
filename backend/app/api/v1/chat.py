import logging

from fastapi import APIRouter, HTTPException, status

from app.api.deps import CurrentOrg
from app.core.database import DbSession
from app.rag.answer import AnswerResult, answer_question
from app.schemas.chat import AskRequest, AskResponse
from app.services.llm import LLMError

logger = logging.getLogger(__name__)

router = APIRouter(tags=["chat"])


@router.post("/ask", response_model=AskResponse)
async def ask(data: AskRequest, org: CurrentOrg, db: DbSession) -> AnswerResult:
    """Answer a question from this workspace's documents, with [n] citations (non-streaming)."""
    try:
        return await answer_question(db, org.organization.id, data.question.strip())
    except LLMError:
        logger.exception("No LLM provider could answer")  # details in logs, not in the response
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="The assistant is unavailable right now, please try again in a minute",
        ) from None
