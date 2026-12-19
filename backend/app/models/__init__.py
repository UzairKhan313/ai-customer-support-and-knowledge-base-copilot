# Import every model here so Alembic (and Base.metadata) can see it.
from app.models.api_key import ApiKey
from app.models.assistant import Assistant, AssistantAvatar, AssistantTone
from app.models.chunk import DocumentChunk
from app.models.conversation import (
    Conversation,
    ConversationChannel,
    FaithfulnessCheck,
    Message,
    MessageRole,
    UnansweredReason,
)
from app.models.document import Document, DocumentSourceType, DocumentStatus
from app.models.evaluation import (
    EvalDataset,
    EvalExperiment,
    EvalQuestion,
    EvalResult,
    EvalRun,
    EvalRunStatus,
)
from app.models.feedback import Feedback, FeedbackRating
from app.models.invitation import Invitation
from app.models.membership import MemberRole, Membership
from app.models.organization import Organization
from app.models.refresh_token import RefreshToken
from app.models.retrieval_log import RetrievalLog
from app.models.user import User

__all__ = [
    "ApiKey",
    "Assistant",
    "AssistantAvatar",
    "AssistantTone",
    "Invitation",
    "MemberRole",
    "Membership",
    "Organization",
    "RefreshToken",
    "User",
    "Document",
    "DocumentSourceType",
    "DocumentStatus",
    "DocumentChunk",
    "Conversation",
    "ConversationChannel",
    "FaithfulnessCheck",
    "Message",
    "MessageRole",
    "UnansweredReason",
    "RetrievalLog",
    "Feedback",
    "FeedbackRating",
    "EvalDataset",
    "EvalQuestion",
    "EvalRun",
    "EvalRunStatus",
    "EvalResult",
    "EvalExperiment",
]
