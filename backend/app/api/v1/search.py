from fastapi import APIRouter

from app.api.deps import CurrentOrg
from app.core.config import settings
from app.core.database import DbSession
from app.retrieval.dense import RetrievedChunk, dense_search
from app.retrieval.hybrid import hybrid_search
from app.retrieval.keyword import keyword_search
from app.retrieval.reranker import get_reranker_service
from app.schemas.search import SearchRequest, SearchResult

router = APIRouter(tags=["search"])


@router.post("", response_model=list[SearchResult])
async def search(data: SearchRequest, org: CurrentOrg, db: DbSession) -> list[RetrievedChunk]:
    """Raw retrieval results (no LLM): see what the assistant would read for a question."""
    organization_id = org.organization.id
    if data.mode == "reranked":
        if not settings.rerank_enabled:  # switched off: plain hybrid order
            return await hybrid_search(db, organization_id, data.query, top_k=data.top_k)
        candidates = await hybrid_search(
            db, organization_id, data.query, top_k=max(settings.rerank_candidates, data.top_k)
        )
        return await get_reranker_service().arerank(data.query, candidates, top_k=data.top_k)
    if data.mode == "hybrid":
        return await hybrid_search(db, organization_id, data.query, top_k=data.top_k)
    if data.mode == "keyword":
        return await keyword_search(db, organization_id, data.query, top_k=data.top_k)
    return await dense_search(db, organization_id, data.query, top_k=data.top_k)
