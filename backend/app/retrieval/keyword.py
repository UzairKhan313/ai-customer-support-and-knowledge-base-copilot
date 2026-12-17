"""
M37: find chunks by EXACT WORDS (product codes, policy names, error messages) — the cases
where meaning-based search (M32) is weak, because "XR-9000" has no "meaning" to embed.

How it works:
1. The question becomes lexemes with PostgreSQL's own rules (the same ones that built
   chunks.search_vector in M28): stop words dropped, words stemmed, so
   "What is the warranty for model XR-9000?" → {warranti, model, xr, -9000}.
2. A chunk matches if it contains ANY of them (OR). plainto_tsquery would require ALL of
   them (AND), so one extra word in a natural question ("How long...") would match nothing.
3. Ranking = sum of each matched word's IDF (inverse document frequency, the core of BM25):
   a word found in few chunks ("XR-9000") counts much more than one found everywhere
   ("warranty"). PostgreSQL's ts_rank / ts_rank_cd have no notion of rarity, and in a test
   ranked a chunk repeating "warranty" five times above the XR-9000 spec sheet.
"""

import uuid

from sqlalchemy import bindparam, text
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.types import Text

from app.retrieval.dense import DEFAULT_TOP_K, RetrievedChunk

_LEXEMES = text("SELECT tsvector_to_array(to_tsvector('english', :query))")

_SEARCH = text(
    """
    WITH terms AS (
        -- quote_literal: a lexeme like '-9000' or o''brien becomes a valid one-word tsquery
        SELECT lexeme, quote_literal(lexeme)::tsquery AS term
        FROM unnest(:lexemes) AS lexeme
    ),
    stats AS (
        -- How many of this organization's chunks contain each word (GIN index → fast)
        SELECT t.lexeme, t.term,
               (SELECT count(*) FROM chunks c
                WHERE c.organization_id = :org AND c.search_vector @@ t.term) AS df
        FROM terms t
    ),
    total AS (SELECT count(*) AS n FROM chunks WHERE organization_id = :org)
    SELECT c.id, c.document_id, d.title, c.content, c.chunk_index, c.page_number, c.heading,
           -- rare word = high score; +1 / +0.5 keep it positive and finite
           sum(ln((total.n + 1.0) / (s.df + 0.5))) AS score
    FROM chunks c
    JOIN documents d ON d.id = c.document_id
    JOIN stats s ON s.df > 0 AND c.search_vector @@ s.term
    CROSS JOIN total
    WHERE c.organization_id = :org            -- tenant isolation: ALWAYS
      AND d.status = 'ready'
    GROUP BY c.id, d.title
    ORDER BY score DESC, c.id
    LIMIT :top_k
    """
).bindparams(bindparam("lexemes", type_=ARRAY(Text)))


async def query_lexemes(db: AsyncSession, query: str) -> list[str]:
    """The searchable words of a question, normalized exactly like the chunks were."""
    result = await db.scalar(_LEXEMES, {"query": query})
    return list(result or [])


async def keyword_search(
    db: AsyncSession,
    organization_id: uuid.UUID,
    query: str,
    *,
    top_k: int = DEFAULT_TOP_K,
) -> list[RetrievedChunk]:
    """The `top_k` chunks of this organization sharing the rarest words with `query`."""
    lexemes = await query_lexemes(db, query.strip())
    if not lexemes:
        return []  # empty, or only stop words ("what is the")

    rows = await db.execute(_SEARCH, {"lexemes": lexemes, "org": organization_id, "top_k": top_k})
    return [
        RetrievedChunk(
            chunk_id=row.id,
            document_id=row.document_id,
            document_title=row.title,
            content=row.content,
            chunk_index=row.chunk_index,
            page_number=row.page_number,
            heading=row.heading,
            score=round(float(row.score), 4),  # IDF sum: compare within one query only
        )
        for row in rows
    ]
