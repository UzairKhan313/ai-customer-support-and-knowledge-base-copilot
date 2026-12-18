# Progress Tracker — AI Support Copilot

Status legend: ⬜ Not started · 🟡 In progress · ✅ Done · ⏭️ Deferred

**Current module:** M50 · Unanswered Question Detection
**Last updated:** 2026-12-18

---

## Phase 0 — Project Setup
| Module | Name | Status | Completed on | Notes |
|---|---|---|---|---|
| M01 | Initialize Repository | ✅ | 2026-12-06 | Empty backend/frontend folders not tracked yet (filled in M03/M04) |
| M02 | Docker Infrastructure | ✅ | 2026-12-06 | MinIO replaced by RustFS (MinIO free images discontinued). Only postgres + redis started; storage deferred to M19 |
| M03 | Initialize Backend | ✅ | 2026-12-06 | uv + official Python 3.12 (Smart App Control blocks uv's Python and .venv .exe launchers → use `uv run python -m <tool>`) |
| M04 | Initialize Frontend | ✅ | 2026-12-06 | Next.js 16.5, React 19, Tailwind 4, shadcn (aria-nova / React Aria style), landing page |
| M05 | Connect Backend to Database | ✅ | 2026-12-06 | Async SQLAlchemy + asyncpg, get_db/DbSession, /health checks DB (503 if down), lifespan disposes engine. Pure-Python SQLAlchemy wheel via [tool.uv.sources] (Windows block) |
| M06 | Database Migrations | ✅ | 2026-12-06 | Alembic (async template), env.py reads DATABASE_URL + Base.metadata, dated file names, modern script.py.mako; first migration enables pgvector (c776185a37db) |
| M07 | Frontend API Client | ✅ | 2026-12-06 | frontend/.env.local (NEXT_PUBLIC_API_URL), lib/api.ts (ApiError, JSON, credentials), TanStack Query provider, useHealth + BackendStatus badge (components/shared/) |

> 🏁 **Phase 0 complete — 2026-12-06**

## Phase 1 — Authentication
| Module | Name | Status | Completed on | Notes |
|---|---|---|---|---|
| M08 | User Model | ✅ | 2026-12-07 | UUID pk + timestamp mixins, users table (migration 178dd418ed1b), UserCreate/UserRead schemas, Argon2 hashing (pwdlib), 4 pytest tests |
| M09 | Signup & Login API | ✅ | 2026-12-07 | POST /auth/signup (201/409/422), POST /auth/login (JWT HS256, 15 min; 401 generic msg, 403 disabled), user_service layer, NormalizedEmail, dummy-hash timing protection, 8 tests |
| M10 | Refresh Token & Logout | ✅ | 2026-12-08 | refresh_tokens table (FK users CASCADE, SHA-256 hash only), httpOnly/SameSite=Lax cookie on /api/v1/auth, rotation + reuse detection, /auth/refresh, /auth/logout (204), 11 tests |
| M11 | Current User Dependency | ✅ | 2026-12-08 | app/api/deps.py: get_current_user (HTTPBearer → JWT → user lookup → is_active), CurrentUser type, GET /auth/me, Swagger Authorize button, 15 tests |
| M12 | Frontend Auth Pages | ✅ | 2026-12-08 | /login + /signup in (auth) route group, react-hook-form + zod (rules match backend), 422/409/401/403 mapped to fields or form error, PasswordInput with show/hide toggle, refresh cookie set cross-origin |
| M13 | Frontend Session Handling | ✅ | 2026-12-08 | In-memory access token, AuthProvider/useAuth, silent session restore via /auth/refresh, single-flight refresh + retry on 401, RequireAuth/GuestOnly guards (client-side, not middleware), safe ?next= redirect, /dashboard page with logout |
| M14 | Google OAuth | ⏭️ | | Deferred — implement later. Backend already supports it (users.google_id, nullable hashed_password) |

## Phase 2 — Organizations & Multi-Tenancy
| Module | Name | Status | Completed on | Notes |
|---|---|---|---|---|
| M15 | Organization Model | ✅ | 2026-12-09 | organizations + memberships (many-to-many, role owner/admin/member, UNIQUE(user,org), CASCADE), signup creates user+org+membership atomically, GET/POST /orgs, slug helper, 21 tests |
| M16 | Tenant Scoping | ✅ | 2026-12-11 | X-Organization-Id header → get_current_org (membership check, same 403 for unknown/foreign org), require_role factory + CurrentOrg/AdminOrg/OwnerOrg, GET/PATCH /orgs/current, test DB copilot_test + conftest fixtures, 27 tests incl. cross-tenant |
| M17 | Team Invitations | ✅ | 2026-12-11 | invitations table (hashed single-use token, 7-day expiry, bound to email), members list/role change/remove (owner protected, no self-change), invite create/list/revoke (admin+), POST /invitations/{token}/accept, 35 tests |
| M18 | Dashboard Shell | ✅ | 2026-12-11 | Sidebar layout, workspace switcher (remembered in localStorage, per-org query cache), Settings → General (rename/create workspace) and Team (invite link, members, roles, revoke), /invite/[token] join page, placeholders for later sections |

> 🏁 **Phase 1 complete — 2026-12-08** (M14 deferred) · **Phase 2 complete — 2026-12-11**

## Phase 3 — Knowledge Base Ingestion
| Module | Name | Status | Completed on | Notes |
|---|---|---|---|---|
| M19 | File Storage Service | ✅ | 2026-12-11 | boto3 StorageService (upload/download/delete, run_in_threadpool), bucket auto-created on startup (warns if storage down), tenant-first keys {org}/{doc}/{safe_filename}, 40 tests |
| M20 | Document Model & Upload API | ✅ | 2026-12-11 | documents table (status pending/processing/ready/failed, columns for later modules), POST /documents/upload (multipart, magic-byte validation, 413/415/400/503), list (paginated)/get/delete, DB↔storage consistency ordering, 51 tests |
| M21 | Background Worker Setup | ✅ | 2026-12-11 | ARQ on Redis: app/core/queue.py (pool in API lifespan, enqueue, job status), WorkerSettings + ping_task, dev-only /jobs/ping & /jobs/{id}, app logging in worker, 55 tests. Run: `uv run python -m arq app.workers.main.WorkerSettings --watch app` |
| M22 | PDF Text Extraction | ✅ | 2026-12-11 | pypdf (pure Python), parsers package: ParsedPage/ParseError, cleaning (whitespace, hyphenation, unwrap lines, header/footer removal on first/last line), parse_pdf with page numbers + clear errors, in-memory PDF factory for tests, 66 tests |
| M23 | DOCX & TXT Extraction | ✅ | 2026-12-11 | DOCX parsed with zipfile + defusedxml (no lxml): sections split at headings, tables as rows, zip-bomb + XML-bomb protection; TXT with UTF-8 → cp1252 → latin-1; ParsedPage.heading; parse_document dispatcher, 77 tests |
| M24 | Website URL Ingestion | ✅ | 2026-12-12 | POST /documents/url (pending doc, instant SSRF check), url_safety (scheme/credentials/local names, DNS → all IPs must be global, IPv4-mapped IPv6), web_parser (httpx streaming, manual redirects re-checked each hop, 5 MB/timeout/content-type limits, BeautifulSoup main-content extraction split at h1-h3), 105 tests |
| M25 | Text Chunking | ✅ | 2026-12-12 | Own recursive character splitter (paragraph → line → sentence → clause → word → hard cut) + greedy merge with whole-piece overlap; 1000 chars / 150 overlap; chunk_pages keeps page_number, heading, global chunk_index, never crosses pages; 115 tests |
| M26 | Duplicate Detection | ✅ | 2026-12-12 | SHA-256 of NFKC-normalized extracted text (not file bytes), status `duplicate` + self-FK duplicate_of_id (SET NULL), partial unique index (org, content_hash) for active docs, find_original_document/apply_content_hash for the worker, run_in_db test fixture, 123 tests |
| M27 | Embedding Service | ✅ | 2026-12-16 | FastEmbed local model BAAI/bge-small-en-v1.5 (384 dims, normalized, free), lazy thread-safe load + lru_cache singleton, query instruction prefix for searches only, heading-prefixed embedding_input, async wrappers via threadpool, model cached in gitignored backend/models_cache, backend moved to WSL Ubuntu, 133 tests |
| M28 | Chunk Storage & Indexes | ✅ | 2026-12-16 | `chunks` table (DocumentChunk): org_id copied for tenant filtering, vector(384) embedding + HNSW index (cosine, m=16, ef_construction=64), generated tsvector (heading + content) + GIN index, unique (document_id, chunk_index), CASCADE on document delete, pgvector Python package, 140 tests |
| M29 | Ingestion Pipeline | ✅ | 2026-12-16 | ARQ `ingest_document_task`: download/fetch → parse → content-hash dedupe → chunk → embed → save chunks + `ready` in one transaction; user-fixable errors → `failed` + message, unexpected → generic message + log; IntegrityError race → `arq.Retry`; idempotent re-runs; jobs queued after upload/URL add; `POST /documents/{id}/retry`; model warmed up at worker start; verified live (PDF 9 chunks, Wikipedia page 226 chunks) |
| M30 | Knowledge Base UI | ✅ | 2026-12-16 | React Aria DropZone/FileTrigger upload, Add-web-page modal (zod), documents table with status badges + retry/delete, polling every 3 s only while something is pending/processing, detail page with chunks (`GET /documents/{id}/chunks`), FormData support in apiFetch, Suspense in dashboard layout + invite page (cacheComponents build fix), duplicate promotion when an original is deleted + retry for orphaned duplicates |

> 🏁 **Phase 3 complete — 2026-12-16**

## Phase 4 — RAG Engine & Chat
| Module | Name | Status | Completed on | Notes |
|---|---|---|---|---|
| M31 | LLM Service | ✅ | 2026-12-17 | `services/llm.py` on the official `openai` SDK (not LiteLLM: its PyPI package was compromised twice in 2026): Groq `openai/gpt-oss-120b` primary, Gemini `gemini-2.5-flash` fallback via their OpenAI-compatible endpoints; SDK retries 429/5xx with backoff, our fallback on any API error or empty answer; `stream()` falls back only before the first token; provider without key = disabled; `scripts/llm_check.py`; 10 tests with httpx2 MockTransport, 173 tests total |
| M32 | Dense (Vector) Retrieval | ✅ | 2026-12-17 | `retrieval/dense.py`: embed query (BGE instruction) → pgvector `<=>` cosine distance, filtered by organization_id + ready documents, `SET LOCAL hnsw.iterative_scan = strict_order` (filter runs after HNSW scan); RetrievedChunk carries title/page/heading/chunk_index for citations; `POST /search` (raw retrieval, no LLM); verified on real data (CV question → CV chunks 0.72, WWII question → Wikipedia 0.76); 181 tests |
| M33 | Basic Answer Endpoint | ✅ | 2026-12-17 | `rag/prompts.py` (grounding rules, numbered sources with title · page · heading, fixed "I don't know" sentence, prompt-injection rule) + `rag/answer.py` (dense top 5 → commit before the LLM call → LLM → citations parsed from the answer, invented numbers dropped, 【n】 normalized to [n]); `POST /chat/ask` → {answer, citations, provider, model}, 503 when no LLM answers; verified live with Groq (correct cited answers, "I don't know" for an unknown question); 195 tests |
| M34 | Conversations & Messages | ✅ | 2026-12-17 | `conversations` (org, owner user_id nullable for widget visitors, channel dashboard/widget, title from first question, last_message_at) + `messages` (role, content, citations as JSONB snapshot, provider/model/latency/tokens, org_id copied); `POST /chat` saves the question first, then the answer; `GET/POST /conversations`, `GET /conversations/{id}/messages`; private per user (404 otherwise); shared `models/types.str_enum`; verified live; 204 tests |
| M35 | Streaming Responses | ✅ | 2026-12-17 | `POST /chat/stream` with FastAPI's built-in SSE (`fastapi.sse`): events start → token… → citations → done (clean content, provider, latency, first_token_ms) or error; conversation checked in a dependency before the stream (404 impossible once streaming); `AnswerStream` + shared `retrieve_sources`/`finish_answer`; `LLMService.stream(on_start=…)` reports the provider; verified live: 228 tokens arriving progressively, first token ≈ 0.4 s warm; 215 tests |
| M36 | Chat UI (Dashboard) | ✅ | 2026-12-18 | 🏁 MVP milestone. `/chat` + `/chat/[conversationId]`: streaming answers (SSE via `fetch` + `lib/sse.ts`), Markdown with numbered citation markers linked to an expandable source list, conversation rail grouped by date, starter questions from ready documents, Stop / Retry / Copy, "I don't know" state; API warms the embedding model at startup |
| M37 | Keyword Search | ✅ | 2026-12-18 | Matches ANY query word (OR, not plainto_tsquery AND); ranked by IDF (rare words such as product codes first) instead of ts_rank_cd; `mode: "keyword"` on `POST /search`; 11 tests |
| M38 | Hybrid Search with RRF | ✅ | 2026-12-18 | `retrieval/fusion.py` (RRF, k=60: ranks only, since cosine and IDF scores are on different scales) + `retrieval/hybrid.py` (20 candidates per search; question embedding runs in a thread alongside the keyword query, because one DB session runs one query at a time); `dense_search_by_vector` split out; `mode: "hybrid"` on `POST /search`; 11 tests |
| M39 | Cross-Encoder Reranking | ✅ | 2026-12-18 | `retrieval/reranker.py`: local cross-encoder via FastEmbed (`Xenova/ms-marco-MiniLM-L-6-v2`, 80 MB; `BAAI/bge-reranker-base` switchable by env), reads heading + chunk with the question, reorders the 20 hybrid candidates to top_k, score = sigmoid → 0–1 relevance; `rerank_enabled` flag; warmed at API startup; `mode: "reranked"` on `POST /search`; `scripts/rerank_check.py` compares models; 8 tests |
| M40 | Query Rewriting | ✅ | 2026-12-18 | `retrieval/rewriter.py`: from the 2nd message on, the LLM turns the follow-up + last 6 messages (≤500 chars each, citation markers removed) into a standalone question, which is searched AND answered; the user's own wording is saved; falls back to the original on LLM failure / empty / overlong reply; `rewrite_enabled` flag (off by default in tests); `conversation_service.recent_history`; used by `POST /chat` and `/chat/stream`; 13 tests |
| M41 | Full Retrieval Pipeline | ✅ | 2026-12-18 | `retrieval/pipeline.py`: rewrite → hybrid (or dense) → rerank (20 candidates → top 5) → context builder (drops repeated text, ≤12k chars); `PipelineConfig` (use_rewrite / use_keyword / use_rerank / top_k, `from_settings()` + overrides for experiments); per-stage timings; `POST /chat`, `/chat/stream` and `/chat/ask` answer the standalone question from the pipeline; rewriter/reranker off by default in tests; 11 tests |
| M42 | Retrieval Logging | ✅ | 2026-12-18 | `retrieval_logs` table (migration `eade841a4328`): question, rewritten query, config, final chunks (score + rank before reranking), all search candidates, per-stage timings + answer time; written with every answer (`/chat`, `/chat/stream`, `/chat/ask`); `GET /conversations/{id}/messages/{id}/retrieval`; dashboard chat "Retrieval" panel (query rewrite, time bar, stages, what the model read, reranker movement); 8 tests |

> 🏁 **Phase 4 complete — 2026-12-18**

## Phase 5 — Assistant & Embeddable Widget
| Module | Name | Status | Completed on | Notes |
|---|---|---|---|---|
| M43 | Assistant Model & API | ✅ | 2026-12-18 | `assistants` table (migration `ee2405229629`: name, tone friendly/professional/concise/formal, company instructions, welcome message, theme colour, preset avatar; one default per org via partial unique index; existing orgs backfilled); default "Copilot" created with every org; `/assistants` CRUD (members read, admin+ write, default can't be deleted → 409); `conversations.assistant_id` (kept per conversation, default takes over if deleted); prompt = our rules first + tone + fenced company instructions; `assistant_id` on `/chat`, `/chat/stream`, `/chat/ask`; 28 tests |
| M44 | Assistant Settings UI | ✅ | 2026-12-18 | `/assistants` list (icon on brand colour, default badge, tone, welcome) + `/assistants/new` and `/assistants/[id]` editor: name, icon (6 presets), colour (8 swatches + hex), welcome message, tone cards with sample sentences, instructions (counters, zod = backend rules); live widget preview that follows the form (readable text on any colour) + test questions answered with UNSAVED settings via new `POST /assistants/preview` (admin, nothing saved); make default / delete; read-only for members; 3 new backend tests |
| M45 | Public API Keys | ✅ | 2026-12-18 | `api_keys` table (migration `9440138f8cbe`, backfills a key for every existing assistant): one public key `pk_…` per assistant + allowed websites (`*.example.com` covers subdomains); domains normalized/validated (`utils/domains.py`); key created with every assistant; `GET /assistants/{id}/api-key`, `POST …/regenerate`, `PUT …/allowed-domains` (admin) |
| M46 | Public Chat API & Rate Limiting | ✅ | 2026-12-18 | `/public/assistant`, `/public/conversations/{id}/messages`, `/public/chat/stream` (X-Widget-Key, no login): website check via Origin, or `X-Embed-Parent` (from `location.ancestorOrigins`) when called from our embed page; anonymous visitors (`conversations.visitor_id`, channel WIDGET) only see their own conversation; Redis fixed-window limits 20/min per visitor + 60/min per IP → 429 + Retry-After (fails open without Redis); streaming shared with dashboard chat (`api/v1/streaming.py`); 31 tests (328 total) |
| M47 | Embed Chat Page | ✅ | 2026-12-18 | `/embed/[assistantId]?key=` (noindex): assistant name, icon, colour, welcome; streaming answers with sources; conversation restored after reload (localStorage, memory fallback); new conversation; close button tells the parent page (postMessage, also on Escape); clear messages for refused websites / bad key / 429 / cut-off answers; chat parts shared with the M44 preview (`components/widget/`); React Query devtools hidden on /embed |
| M48 | Widget Script | ✅ | 2026-12-18 | `public/widget.js`: one `<script>` tag (data-assistant-id, data-key, data-color, data-position); Shadow DOM so the site's CSS can't break it; bubble opens a lazily created iframe; Escape / close button; full screen on phones; reduced motion. Assistant page has an "Install on your website" tab: allowed websites, copy-paste snippet, public key (copy / new key), local test page `frontend/widget-test` (inside `frontend`: `python -m http.server 5500 --directory widget-test`; `npx serve` returned 404 for everything on Windows). Tested end-to-end in a browser |

> 🏁 **Phase 5 complete — 2026-12-18**

## Phase 6 — Analytics & Feedback
| Module | Name | Status | Completed on | Notes |
|---|---|---|---|---|
| M49 | User Feedback | ✅ | 2026-12-19 | `feedback` table (migration `375e0f8502e9`): one rating per answer (unique message_id, upsert with ON CONFLICT so double clicks can't make two rows), up/down + optional comment (👎 only, max 1000); `PUT/DELETE /conversations/{id}/messages/{id}/feedback` (own conversations) and `/public/...` (widget, own visitor_id); ratings returned on messages (`selectin` relationship) and shown again after reload; shared `FeedbackButtons` (👍 / 👎, 👎 asks "what was wrong?", same thumb again = take back, optimistic with rollback) in dashboard chat + widget; 16 tests |
| M50 | Unanswered Question Detection | ⬜ | | |
| M51 | Analytics API | ⬜ | | |
| M52 | Analytics Dashboard | ⬜ | | |

## Phase 7 — RAG Evaluation
| Module | Name | Status | Completed on | Notes |
|---|---|---|---|---|
| M53 | Evaluation Dataset | ⬜ | | |
| M54 | Retrieval Metrics | ⬜ | | |
| M55 | RAGAS Evaluation Runner | ⬜ | | |
| M56 | Retrieval Comparison Experiments | ⬜ | | |
| M57 | Live Hallucination Check | ⬜ | | |

## Phase 8 — Quality & Launch
| Module | Name | Status | Completed on | Notes |
|---|---|---|---|---|
| M58 | Backend Tests | ⬜ | | |
| M59 | CI Pipeline | ⬜ | | |
| M60 | Deployment | ⬜ | | |
| M61 | Documentation & Portfolio | ⬜ | | 🏁 Portfolio milestone |

---

## Progress Log
Add one entry each time you finish a module (newest at the top).

| Date | Module | What was done | Issues / learnings |
|---|---|---|---|
| 2026-12-19 | M49 | URL includes the conversation so ownership is checked first (a message id alone would let anyone rate it); upsert = one statement, no race; new ORM objects get `feedback=None` so reading it never triggers an async lazy load; widget answers get their real id from the `done` event before they can be rated | Hand-copied backend: migration not created (table missing) and old imports left in public.py → replaced with tested files. Test messages inserted in one transaction got the same created_at (random order) → commit separately |
| 2026-12-18 | M45–M48 | A widget key is public by design (it sits in the website's HTML): protection = allowed websites + rate limits + only reading the knowledge base. The iframe runs on our domain, so the API sees our Origin → the embed page reports the real website from `location.ancestorOrigins`, which the framing page can't fake. Visitors are anonymous → a random visitor id in localStorage scopes their conversation | Migration must be applied (`alembic upgrade head`) or every assistant call fails. Fixed during E2E: React Query devtools covered the widget bubble (now hidden on /embed); Escape only worked when focus was on the website (the iframe now forwards it); bubble overlapped the full-screen chat on phones |
| 2026-12-17 | M35 | SSE = one long HTTP response of `event:`/`data:` blocks; once the first byte is sent the status code is fixed → validate in dependencies, report later failures as an `error` event; yield-dependencies (DB session) stay open until the stream ends; stream raw tokens, send the cleaned text in `done` | Cold start: the first question after an API restart waits ≈ 2–4 s for the embedding model to load (warm: ≈ 0.4 s to first token) → warm it up at API startup. `test_invite_link_works_only_once` failed once (unrelated, code unchanged since M17) → re-run |
| 2026-12-17 | M34 | Store citations as a snapshot, not FKs to chunks (chunks get deleted/re-processed); save the user's message before the slow/fallible LLM call; assigning func.now() to an ORM attribute expires it (lazy load → MissingGreenlet in async) → use Python datetimes | `api/v1/conversations.py` was missing (ImportError at startup) and `__all__` had a merged name; 500s until `alembic upgrade head` was run — tests use create_all, so they can't catch a missing migration |
| 2026-12-17 | M33 | RAG = retrieve → numbered sources in the prompt → cite → map citations back; a fixed refusal sentence makes "I don't know" detectable; never hold a DB transaction during a slow external call; test the LLM path with a fake, then check the real model by hand | gpt-oss cites with 【1】 (OpenAI-style brackets) despite the prompt → citations were empty in the live test; fixed by normalizing to [n] + "plain square brackets" in the rules |
| 2026-12-17 | M32 | Score = 1 − cosine distance, but only the ranking is meaningful (unrelated text still ≈ 0.4–0.5 with BGE) → no fixed score cut-off; HNSW filters after the index scan → iterative scans for tenant filters; tenant filter in EVERY retrieval query | documents router was included twice in router.py (fixed). Seen in results: PDF text sometimes misses spaces between lines ("KhanFull Stack"), Wikipedia chunks keep "[ 1 ]" citation markers → extraction clean-up later |
| 2026-12-17 | M31 | Providers speaking the same API format → one SDK, swap base_url/key/model; retry (same provider, transient) vs fallback (next provider); never switch providers mid-stream; reasoning models need `reasoning_effort` + enough max_tokens | Groq retired llama-3.3-70b-versatile (Aug 2026) and Google shut down gemini-2.0-flash (Jun 2026) → model names live in .env; openai SDK 3.x uses httpx2 (Pydantic's fork) |
| 2026-12-16 | M30 | `refetchInterval` as a function = poll only while needed; `mutate` + callbacks for fire-and-forget actions, `mutateAsync` + try/catch only when awaiting (forms, sequential uploads); FormData must not get a manual Content-Type; with cacheComponents, URL reads in a layout need `<Suspense>` on dynamic routes | `next build` failed on `/invite/[token]` (M17) and the new `[documentId]` route → Suspense boundaries; deleting an original left its duplicate without chunks → oldest duplicate now takes over |
| 2026-12-16 | M29 | API never does heavy work: save row + queue job; worker owns processing; one transaction for chunks + status; idempotent jobs; user-facing vs internal error messages | Worker wasn't running → documents stuck on Queued (diagnosed with `/jobs/ping`); stray `functions = [...]` line pasted into config.py; WorkerSettings class accidentally deleted. Web pages keep some navigation noise (e.g. Wikipedia language list) → improve extraction later |
| 2026-12-16 | M28 | Two search paths: vector (meaning, HNSW graph index, `<=>` cosine distance) + keyword (tsvector, GIN inverted index, stemming refunds→refund); generated column = Postgres keeps keywords in sync; denormalized org_id = no join + tenant safety | Alembic autogenerate doesn't import pgvector → add `import pgvector.sqlalchemy` by hand; run `ruff check --fix` + `ruff format` on generated migrations |
| 2026-12-16 | M27 | Embeddings turn text into vectors so similar meaning = close vectors; normalized → cosine = dot product; queries get an instruction prefix, documents don't; model loads once per process | Smart App Control blocked FastEmbed's compiled mmh3 → backend now runs in WSL Ubuntu (git + frontend stay in PowerShell). Running pytest from PowerShell fails with 'Application Control policy' — use Ubuntu |
| 2026-12-12 | M26 | Duplicates crowd top-k results; dedup per tenant; partial unique index = DB guarantee for active docs only; race → IntegrityError → job retry | Step 3 (service functions) was skipped at first → added after 3 test failures |
| 2026-12-12 | M25 | Why chunk (512-token model limit, vague whole-doc vectors, LLM context); size = precision vs context trade-off (measure in M56); overlap for boundary answers | langchain-text-splitters skipped (33 deps, 7 compiled) → own ~80-line splitter. Chars÷4 ≈ tokens instead of a compiled tokenizer |
| 2026-12-12 | M24 | SSRF and defense in depth (API + fetch time); web pages are mostly noise → main-content extraction; MockTransport for network tests | trafilatura skipped (lxml/regex/charset_normalizer compiled) → httpx + beautifulsoup4. Known limit: DNS rebinding (needs egress proxy in prod). test_web_parser.py was missing → added |
| 2026-12-11 | M23 | A .docx is a ZIP of XML; uploaded files are hostile input; headings kept as context for chunks | python-docx skipped (lxml is compiled → Smart App Control risk) |
| 2026-12-11 | M22 | PDFs are drawing instructions → extracted text needs cleaning; conservative rules; page numbers kept for citations | pypdf chosen over PyMuPDF (compiled, AGPL). Header remover first checked 2 edge lines and deleted real content → limited to 1 |
| 2026-12-11 | M21 | Producer/queue/consumer; worker is a separate process; pass IDs not objects; idempotent jobs; 202 Accepted | Now 3 terminals: API, worker, frontend |
| 2026-12-11 | M20 | Upload API; validate bytes not names; order DB/storage steps so failures stay harmless; 404 for other tenants' docs | tests/test_documents.py was missing from the first push → added afterwards |
| 2026-12-11 | M19 | Object storage for file bytes, DB for metadata; S3 API = swap provider via .env; path traversal protection | boto3 (pure Python) instead of aioboto3 (aiohttp compiled → Smart App Control risk) |
| 2026-12-11 | M18 | Dashboard shell + org switcher + team settings + invite acceptance page | X-Organization-Id sent explicitly per request; query keys include org id; RouterProvider for React Aria links |
| 2026-12-11 | M17 | Domain error hierarchy mapped to HTTP in routes; every tenant query filtered by organization_id; SET NULL vs CASCADE | No emails in v1: invite_url is copied manually; frontend /invite/[token] page comes in M18 |
| 2026-12-11 | M16 | Tenant isolation enforced by one dependency; first DB-backed tests (separate DB, truncate per test, dependency_overrides) | Postgres collation mismatch (image glibc changed) → REFRESH COLLATION VERSION + REINDEX; create test DB with `docker exec copilot-postgres createdb -U copilot copilot_test` |
| 2026-12-09 | M15 | Multi-tenancy foundation; flush vs commit; composing service functions into one atomic transaction | E2E caught whitespace-only org name passing validation → StringConstraints(strip_whitespace=True) + regression test. Users created before M15 have no org (create one via POST /orgs) |
| 2026-12-08 | M14 | Skipped for now — "Continue with Google" to be added later | — |
| 2026-12-08 | M13 | Session handling end to end: reload keeps you logged in, logout ends the session | Route protection is client-side: refresh cookie is path-scoped to the backend, so Next.js middleware can't see it. Refresh must be single-flight or M10 reuse detection logs the user out |
| 2026-12-08 | M12 | Auth pages, validation on both sides, server error mapping, reusable FormField + PasswordInput | Postgres container stopped → 'Connect call failed 5432'; refresh_tokens migration not applied → run `alembic upgrade head` after pulling/adding migrations |
| 2026-12-08 | M11 | FastAPI dependencies as typed per-route middleware; 401 vs 403; distinct 'Token expired' message for frontend refresh | 'Not found' when testing /me: full path is /api/v1/auth/me; old tokens give 'User not found' after DB reset |
| 2026-12-08 | M10 | Hybrid auth: stateless access JWT + stored (hashed) refresh token; first foreign key; cookie security (httpOnly, SameSite, path) | Discussed stateless vs hybrid: only refresh tokens are stored (hashed), access tokens never; DB-backed state still scales horizontally |
| 2026-12-07 | M09 | Route → service → model layering; PyJWT access tokens; email normalisation in schema; IntegrityError as duplicate guard; run_in_threadpool for Argon2 | Decoding token in terminal: placeholder text pasted → 'Not enough segments'; use Invoke-RestMethod to fetch token |
| 2026-12-07 | M08 | First real table via autogenerate; model vs schema separation; password hashing; pytest set up | Remember: normalise email to lowercase in M09 signup/login |
| 2026-12-06 | M07 | API client + TanStack Query + backend status badge (online / DB unavailable / offline) | Next.js reads env only from frontend/ → separate .env.local; added !.env.example to frontend/.gitignore |
| 2026-12-06 | M06 | alembic init -t async, env.py wired to settings/models, compare_type, migration `enable pgvector extension`, README migration commands | Generated template failed ruff → modernized script.py.mako so future migrations are clean |
| 2026-12-06 | M05 | database.py (engine, session factory, Base with naming convention, get_db), DB health check, lifespan | SQLAlchemy compiled ext blocked by Smart App Control → pure-Python wheel; asyncpg OK. Expect more blocks with ML packages (M22+) → consider WSL |
| 2026-12-06 | M04 | create-next-app (src dir, @/* alias), shadcn init + button/input/label/card/sonner, layout metadata + Toaster, landing page | `&` in folder name broke npm .cmd shims → renamed folder to ai-customer-support-and-knowledge-base-copilot and rebuilt .venv |
| 2026-12-06 | M03 | FastAPI app factory, pydantic-settings config (reads root .env), /api/v1/health, CORS, ruff | Windows Application Control blocked uv-managed Python and uvicorn.exe → official Python + `python -m uvicorn`; VS Code needed restart for uv PATH |
| 2026-12-06 | M02 | docker-compose.yml (pgvector/pg16, redis 7, rustfs), S3_* env vars, README getting started | MinIO images no longer published → switched to RustFS; storage container deferred to M19 |
| 2026-12-06 | M01 | Repo initialized, .gitignore, .gitattributes, .env.example, README, docs tracked; pushed to GitHub | Created .env instead of .env.example at first; docs/ was ignored at first — both fixed |
| 2026-12-06 | — | Project planned, PRD written, progress tracker created | — |
