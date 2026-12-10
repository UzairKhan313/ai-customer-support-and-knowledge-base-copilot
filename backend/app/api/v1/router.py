from fastapi import APIRouter

from app.api.v1 import auth, documents, health, organizations, team

api_router = APIRouter()
api_router.include_router(health.router)
api_router.include_router(auth.router, prefix="/auth")
api_router.include_router(organizations.router, prefix="/orgs")
api_router.include_router(team.router, prefix="/orgs/current")
api_router.include_router(team.accept_router, prefix="/invitations")
api_router.include_router(documents.router, prefix="/documents")
