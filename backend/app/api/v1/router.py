from fastapi import APIRouter

from app.api.v1 import (
    analytics,
    assistants,
    auth,
    chat,
    conversations,
    documents,
    evaluation,
    health,
    jobs,
    organizations,
    public,
    search,
    team,
)
from app.core.config import settings

api_router = APIRouter()
api_router.include_router(health.router)
api_router.include_router(auth.router, prefix="/auth")
api_router.include_router(organizations.router, prefix="/orgs")
api_router.include_router(team.router, prefix="/orgs/current")
api_router.include_router(team.accept_router, prefix="/invitations")
api_router.include_router(documents.router, prefix="/documents")
api_router.include_router(search.router, prefix="/search")
api_router.include_router(chat.router, prefix="/chat")
api_router.include_router(assistants.router, prefix="/assistants")
api_router.include_router(public.router, prefix="/public")
api_router.include_router(analytics.router, prefix="/analytics")
api_router.include_router(evaluation.router, prefix="/evaluation")

api_router.include_router(conversations.router, prefix="/conversations")

if settings.is_development:
    # Debug endpoints for the job queue: never exposed in production
    api_router.include_router(jobs.router, prefix="/jobs")
