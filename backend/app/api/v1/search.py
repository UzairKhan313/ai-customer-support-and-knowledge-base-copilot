from fastapi import APIRouter

from app.api.deps import CurrentOrg
from app.core.database import DbSession
from app.retrieval.dense import RetrievedChunk, dense_search
from app.retrieval.hybrid import hybrid_search
from app.retrieval.keyword import keyword_search
from app.schemas.search import SearchRequest, SearchResult

router = APIRouter(tags=["search"])


@router.post("", response_model=list[SearchResult])
async def search(data: SearchRequest, org: CurrentOrg, db: DbSession) -> list[RetrievedChunk]:
    """Raw retrieval results (no LLM): see what the assistant would read for a question."""
    if data.mode == "hybrid":
        return await hybrid_search(db, org.organization.id, data.query, top_k=data.top_k)
    if data.mode == "keyword":
        return await keyword_search(db, org.organization.id, data.query, top_k=data.top_k)
    return await dense_search(db, org.organization.id, data.query, top_k=data.top_k)
