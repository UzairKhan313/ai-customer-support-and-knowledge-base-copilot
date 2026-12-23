from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

# .env lives in the repo root: backend/app/core/config.py -> parents[3] = repo root
ROOT_DIR = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=ROOT_DIR / ".env",
        env_file_encoding="utf-8",
        extra="ignore",  # .env also has frontend/docker vars we don't need here
    )

    app_name: str = "AI Support Copilot API"
    app_env: str = "development"
    api_v1_prefix: str = "/api/v1"

    # Comma-separated in .env, e.g. "http://localhost:3000,http://127.0.0.1:3000"
    backend_cors_origins: str = "http://localhost:3000"
    database_url: str
    # JWT (access tokens)
    jwt_secret_key: str  # required: no default, must come from .env
    jwt_algorithm: str = "HS256"
    jwt_access_token_expire_minutes: int = 15
    jwt_refresh_token_expire_days: int = 7

    # Cookies: must be True in production (HTTPS only); False for local http://localhost
    cookie_secure: bool = False
    frontend_url: str = "http://localhost:3000"
    invitation_expire_days: int = 7
    # S3-compatible object storage (RustFS locally; Cloudflare R2 / Supabase Storage in production)
    s3_endpoint: str = "http://localhost:9000"
    s3_access_key: str  # required: no default, must come from .env
    s3_secret_key: str  # required
    s3_bucket: str = "documents"
    s3_region: str = "us-east-1"
    # Uploads
    max_upload_size_mb: int = 10
    # Web pages are fetched again after this many hours, to notice changes (M62). 0 = never
    url_refresh_hours: int = 24

    # Embeddings (local model)
    embedding_model: str = "BAAI/bge-small-en-v1.5"
    embedding_cache_dir: str = str(ROOT_DIR / "backend" / "models_cache")  # gitignored
    embedding_batch_size: int = 32
    # BGE's recommended instruction for short search queries (compare with/without in M56)
    embedding_query_instruction: str = "Represent this sentence for searching relevant passages: "

    # Reranking (M39): a local cross-encoder reorders the best hybrid candidates.
    # MiniLM-L-6 (80 MB) is fast on a weak CPU; "BAAI/bge-reranker-base" (1 GB) is the
    # heavier option from the PRD. Compare both with: uv run python -m scripts.rerank_check
    rerank_enabled: bool = True
    reranker_model: str = "Xenova/ms-marco-MiniLM-L-6-v2"
    rerank_candidates: int = 20  # hybrid results the reranker reads before keeping top_k

    # Query rewriting (M40): follow-ups like "what about laptops?" become standalone
    # questions before searching. Costs one short LLM call, only from the 2nd message on.
    rewrite_enabled: bool = True
    rewrite_history_messages: int = 6  # the last 3 questions + answers

    # Full retrieval pipeline (M41): rewrite → hybrid search → rerank → context
    keyword_search_enabled: bool = True  # False = dense search only (no hybrid)
    context_max_chars: int = 12_000  # sources in one prompt, ≈ 3,000 tokens

    # LLM providers (M31): a provider without an API key is disabled
    groq_api_key: str = ""
    groq_model: str = "openai/gpt-oss-120b"
    groq_reasoning_effort: str = "low"  # gpt-oss thinks first: low = faster, fewer tokens
    gemini_api_key: str = ""
    gemini_model: str = "gemini-2.5-flash"
    gemini_reasoning_effort: str = "none"  # "none" (no thinking) only works on 2.5 models
    llm_timeout_seconds: float = 30.0
    llm_max_retries: int = 2  # per provider, with backoff (429 / 5xx / timeouts)

    # Public widget chat (M46): messages per minute, per visitor and per IP address
    widget_rate_limit_per_visitor: int = 20
    widget_rate_limit_per_ip: int = 60

    # Unanswered questions (M50): an answer whose BEST source scored below this reranker
    # relevance (0–1) is flagged "low confidence". Only used when reranking is on (its
    # scores are comparable between questions; hybrid/RRF scores aren't).
    unanswered_min_relevance: float = 0.1

    # LangSmith tracing (optional): every LLM call and search, step by step, in LangSmith's
    # UI. Off unless switched on AND a key is set. Free plan: 5,000 traces/month (no card =
    # hard limit, no bill). Note: traces contain the questions and document text.
    langsmith_tracing: bool = False
    langsmith_api_key: str = ""
    langsmith_project: str = "ai-support-copilot"
    langsmith_endpoint: str = "https://api.smith.langchain.com"

    # Evaluation runs (M55): ~5 LLM calls per question (answer + 4 judge calls)
    eval_max_questions: int = 50  # per run: protects the free LLM quota
    eval_pause_seconds: float = 2.0  # between questions: stay under requests-per-minute limits

    # Live hallucination check (M57): after each answer, the worker asks the LLM whether
    # every claim is backed by the sources. One extra LLM call per answer: switch it off
    # if the free quota runs low. An answer whose share of supported claims is below
    # hallucination_flag_below is flagged (1.0 = flag as soon as one claim isn't supported).
    hallucination_check_enabled: bool = True
    hallucination_flag_below: float = 1.0

    # Redis (job queue)
    redis_url: str = "redis://localhost:6379/0"

    @property
    def max_upload_bytes(self) -> int:
        return self.max_upload_size_mb * 1024 * 1024

    @property
    def cors_origins(self) -> list[str]:
        return [o.strip() for o in self.backend_cors_origins.split(",") if o.strip()]

    @property
    def is_development(self) -> bool:
        return self.app_env == "development"


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
