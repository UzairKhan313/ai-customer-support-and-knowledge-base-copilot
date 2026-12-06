# PRD — AI Customer Support & Knowledge Base Copilot

**Owner:** Uzair Khan
**Version:** 1.0
**Date:** December 2026
**Status:** Draft

---

## 1. Overview

A multi-tenant SaaS platform where any business can create its own AI customer support assistant. They upload documents, add website URLs, customize the assistant, and embed it on their website, with no developers or model training needed.

Customer questions are answered by a **RAG (Retrieval-Augmented Generation)** pipeline grounded only in that business's knowledge base. Every answer comes with **source citations**.

**Example:** TechStore signs up, uploads its return policy PDF and FAQ page, and embeds the widget. A customer asks *"Can I return a product after 15 days?"*. The assistant retrieves the relevant policy section and answers with a citation to `return-policy.pdf, page 2`.

---

## 2. Problem

- Small and mid-size businesses answer the same support questions over and over.
- Generic chatbots hallucinate and don't know company-specific policies.
- Building a custom RAG system requires AI engineering skills most businesses don't have.

## 3. Goals

| # | Goal |
|---|------|
| G1 | A business can go from signup to a working embedded chatbot in under 10 minutes |
| G2 | Answers are grounded in the tenant's documents and include citations |
| G3 | Each tenant's data is fully isolated |
| G4 | Retrieval quality is measurable (precision, recall, faithfulness) |
| G5 | The entire system can be developed and demoed at **$0 cost** |

## 4. Non-Goals (v1)

- Billing and paid subscriptions
- Live human agent handoff
- Voice support
- Fine-tuning models
- Integrations with Zendesk, Intercom, Slack, etc.
- Multi-language UI (the content itself may be any language the LLM supports)

## 5. Target Users

| Persona | Description | Main needs |
|---------|-------------|------------|
| **Org Owner** | Business owner or admin who signs up | Create assistant, upload knowledge, embed widget, view analytics |
| **Team Member** | Support staff invited by the owner | Manage documents, review unanswered questions |
| **End Customer** | Visitor on the business's website | Get fast, accurate answers |

## 6. User Roles & Permissions

| Action | Owner | Admin | Member |
|--------|:-----:|:-----:|:------:|
| Manage org settings & delete org | ✅ | ❌ | ❌ |
| Invite / remove members | ✅ | ✅ | ❌ |
| Create / edit assistants | ✅ | ✅ | ❌ |
| Upload / delete documents | ✅ | ✅ | ✅ |
| View analytics & conversations | ✅ | ✅ | ✅ |
| Run evaluations | ✅ | ✅ | ❌ |

---

## 7. Tech Stack (100% Free for Development)

| Layer | Technology |
|-------|------------|
| Frontend | Next.js (App Router), TypeScript, Tailwind CSS, shadcn/ui, TanStack Query |
| Backend | Python 3.12, FastAPI, SQLAlchemy 2 (async), Alembic, Pydantic v2 |
| Database | PostgreSQL 16 + pgvector (Docker locally; Supabase free tier for deployment) |
| Keyword search | PostgreSQL full-text search (`tsvector`) |
| Cache / Queue | Redis (Docker locally; Upstash free tier for deployment) |
| Background jobs | ARQ |
| File storage | MinIO (Docker locally; Supabase Storage or Cloudflare R2 for deployment) |
| Embeddings | `BAAI/bge-small-en-v1.5` via FastEmbed, run locally on CPU (384 dimensions) |
| Reranker | `BAAI/bge-reranker-base` or `cross-encoder/ms-marco-MiniLM-L-6-v2`, run locally |
| LLM | Groq (primary) + Google Gemini Flash (fallback), both through LiteLLM |
| Parsing | pypdf / PyMuPDF, python-docx, trafilatura |
| Chunking | langchain-text-splitters |
| Evaluation | RAGAS |
| Auth | JWT (access + refresh) + Google OAuth |
| CI | GitHub Actions |
| Deployment | Vercel (frontend), Hugging Face Spaces or Render (backend) |

> **Free-tier rule:** all development runs locally in Docker. Hosted free tiers are only used for the LLM API and the final demo deployment.

---

## 8. System Architecture

```
┌────────────────────┐        ┌──────────────────────────────────────────┐
│  Next.js Dashboard │◄──────►│              FastAPI Backend              │
│  (org owners)      │  REST  │                                          │
└────────────────────┘  + SSE │  Auth │ Orgs │ Documents │ Chat │ Eval   │
                              │                                          │
┌────────────────────┐        │  ┌────────────┐   ┌───────────────────┐  │
│ Embed Widget       │◄──────►│  │ RAG Engine │   │ Ingestion Service │  │
│ (customer website) │ public │  └─────┬──────┘   └─────────┬─────────┘  │
└────────────────────┘  key   └────────┼────────────────────┼────────────┘
                                       │                    │ enqueue
                     ┌─────────────────┼──────┐       ┌─────▼──────┐
                     │ PostgreSQL + pgvector  │◄──────│ ARQ Worker │
                     │ (data, vectors, FTS)   │       └─────┬──────┘
                     └────────────────────────┘             │
                     ┌────────────┐  ┌────────────┐   ┌─────▼──────┐
                     │   Redis    │  │ Groq/Gemini│   │   MinIO    │
                     │ (queue,    │  │ (LLM API)  │   │  (files)   │
                     │ rate limit)│  └────────────┘   └────────────┘
                     └────────────┘
```

### 8.1 Retrieval Pipeline

```
User query
  → Query rewriting (uses conversation history)
  → Dense search (pgvector, top 30)   ┐
  → Keyword search (FTS, top 30)      ┘→ Reciprocal Rank Fusion
  → Cross-encoder reranking (top 5–8)
  → Context construction (numbered sources)
  → LLM generation (streamed)
  → Answer + citations (document, page, snippet)
```

### 8.2 Ingestion Pipeline

```
Upload / URL → Store file → Enqueue job → Extract text → Clean
  → Duplicate check (SHA-256) → Chunk → Embed → Save chunks
  → Mark document "ready"
```

---

## 9. Data Model (Core Tables)

Every tenant-owned table has an `organization_id` column.

| Table | Key fields |
|-------|------------|
| `users` | id, email, password_hash, name, google_id, created_at |
| `organizations` | id, name, slug, created_at |
| `memberships` | id, user_id, organization_id, role |
| `invitations` | id, organization_id, email, role, token, expires_at |
| `refresh_tokens` | id, user_id, token_hash, expires_at, revoked |
| `assistants` | id, organization_id, name, system_prompt, tone, theme, welcome_message |
| `api_keys` | id, assistant_id, public_key, allowed_domains |
| `documents` | id, organization_id, title, source_type, source_url, file_path, content_hash, status, error, created_at |
| `chunks` | id, document_id, organization_id, content, embedding (vector), tsv (tsvector), page, chunk_index, metadata |
| `conversations` | id, organization_id, assistant_id, channel (dashboard/widget), created_at |
| `messages` | id, conversation_id, role, content, citations (json), created_at |
| `retrieval_logs` | id, message_id, query, rewritten_query, retrieved_chunk_ids, scores, latency_ms |
| `feedback` | id, message_id, rating (up/down), comment |
| `eval_datasets` | id, organization_id, name |
| `eval_questions` | id, dataset_id, question, expected_answer, relevant_document_ids |
| `eval_runs` | id, dataset_id, config (json), metrics (json), created_at |

---

## 10. Non-Functional Requirements

| Area | Requirement |
|------|-------------|
| Isolation | No query ever returns another organization's data |
| Performance | First streamed token in < 3 s (excluding LLM provider delays) |
| Ingestion | A 50-page PDF is processed in < 2 minutes locally |
| Security | Hashed passwords (bcrypt/argon2), httpOnly cookies, CORS allowlist, rate limiting on public endpoints |
| Reliability | Failed ingestion jobs keep their error message and can be retried |
| Cost | $0 for development and demo |
| Code quality | Type hints, linting (ruff, eslint), tests for core services |

## 11. Success Metrics

- Retrieval recall@5 ≥ 0.80 on the evaluation dataset
- RAGAS faithfulness ≥ 0.85
- Hybrid + rerank measurably beats dense-only on the experiment page
- Positive feedback rate ≥ 70% in the demo

## 12. Risks & Mitigations

| Risk | Mitigation |
|------|------------|
| Free LLM rate limits (429 errors) | LiteLLM fallback Groq → Gemini, retry with backoff |
| Free hosted DB size limit (500 MB on Supabase) | Small embedding model (384 dims), demo data only |
| Local models slow on weak CPU | Rerank only the top 20–30 chunks; cache embeddings |
| Free hosted services pause when inactive | Keep a local Docker demo as backup; document a wake-up step |
| Cross-tenant data leak | Single tenant-scoping dependency + tests that try to access another org's data |

---

# 13. Implementation Modules

Each module is **small, independent, and testable**, roughly 2–6 hours of work. Complete them in order; each lists its dependencies.

**Module format:** Goal → Tasks → Done when.

---

## Phase 0 — Project Setup

### M01 · Initialize Repository
**Goal:** Create the monorepo structure.
**Tasks:**
- Create a GitHub repo `ai-support-copilot`
- Create folders `frontend/`, `backend/`, `docs/`
- Add root `README.md`, `.gitignore`, `.env.example`
**Done when:** The repo is pushed to GitHub with the folder structure.
**Depends on:** —

### M02 · Docker Infrastructure
**Goal:** Run all services locally with one command.
**Tasks:**
- `docker-compose.yml` with `pgvector/pgvector:pg16`, `redis:7`, `minio/minio`
- Named volumes for data persistence
- Ports and credentials read from `.env`
**Done when:** `docker compose up -d` starts all 3 services, and you can connect to Postgres with a DB client.
**Depends on:** M01

### M03 · Initialize Backend
**Goal:** Get a running FastAPI app.
**Tasks:**
- Set up the project with `uv` (or poetry); install `fastapi`, `uvicorn`, `pydantic-settings`
- Folder structure: `app/api/v1`, `app/core`, `app/models`, `app/schemas`, `app/services`, `app/workers`
- `app/core/config.py` loads settings from `.env`
- `GET /api/v1/health` returns `{"status": "ok"}`
- Add CORS middleware for `http://localhost:3000`
- Set up `ruff` for linting
**Done when:** `uvicorn app.main:app --reload` runs, and `/docs` shows the health endpoint.
**Depends on:** M01

### M04 · Initialize Frontend
**Goal:** Get a running Next.js app with the UI kit.
**Tasks:**
- `npx create-next-app@latest frontend` (TypeScript, Tailwind, App Router, ESLint)
- Initialize shadcn/ui; add `button`, `input`, `card`, `form`, `toast`
- Base layout, font, and a simple landing page
**Done when:** `npm run dev` shows the landing page at `localhost:3000`.
**Depends on:** M01

### M05 · Connect Backend to Database
**Goal:** The backend can talk to PostgreSQL.
**Tasks:**
- Install `sqlalchemy[asyncio]`, `asyncpg`
- `app/core/database.py`: async engine, `async_sessionmaker`, `Base` class
- `get_db` FastAPI dependency that yields a session
- Health endpoint also checks the DB (`SELECT 1`)
**Done when:** `/health` returns `{"status":"ok","db":"ok"}`.
**Depends on:** M02, M03

### M06 · Database Migrations
**Goal:** Manage the schema with Alembic.
**Tasks:**
- Initialize Alembic with async support
- First migration: `CREATE EXTENSION IF NOT EXISTS vector;`
- Add `make migrate` / script commands
**Done when:** `alembic upgrade head` runs cleanly and the `vector` extension exists.
**Depends on:** M05

### M07 · Frontend API Client
**Goal:** One clean way for the frontend to call the backend.
**Tasks:**
- `NEXT_PUBLIC_API_URL` env variable
- `lib/api.ts` fetch wrapper (JSON, credentials, error handling)
- Set up the TanStack Query provider
- Show backend health on the landing page as a test
**Done when:** The frontend displays the "Backend: ok" status from the API.
**Depends on:** M03, M04

---

## Phase 1 — Authentication

### M08 · User Model
**Goal:** Store users securely.
**Tasks:**
- `User` SQLAlchemy model + migration
- Password hashing utilities (`passlib[bcrypt]` or `argon2-cffi`)
- Pydantic schemas: `UserCreate`, `UserRead`
**Done when:** The migration creates the `users` table, and the hash/verify functions pass a unit test.
**Depends on:** M06

### M09 · Signup & Login API
**Goal:** Users can register and log in.
**Tasks:**
- `POST /auth/signup`: validate, check for duplicate email, create user
- `POST /auth/login`: verify password, issue a JWT access token (15 min)
- JWT utilities with `python-jose` or `pyjwt`
**Done when:** You can sign up and log in from Swagger and receive a token.
**Depends on:** M08

### M10 · Refresh Token & Logout
**Goal:** Users stay logged in securely.
**Tasks:**
- `refresh_tokens` table (store a hash, not the raw token)
- Set the refresh token as an httpOnly cookie on login (7 days)
- `POST /auth/refresh` and `POST /auth/logout` (revokes the token)
**Done when:** Refresh issues a new access token, and logout makes the refresh token invalid.
**Depends on:** M09

### M11 · Current User Dependency
**Goal:** Protect endpoints.
**Tasks:**
- `get_current_user` dependency (decode JWT, load user, 401 on failure)
- `GET /auth/me`
**Done when:** `/auth/me` works with a valid token and returns 401 without one.
**Depends on:** M09

### M12 · Frontend Auth Pages
**Goal:** UI for signup and login.
**Tasks:**
- `/signup` and `/login` pages with react-hook-form + zod validation
- Call the APIs and show errors with toasts
**Done when:** You can sign up and log in from the browser.
**Depends on:** M07, M09

### M13 · Frontend Session Handling
**Goal:** Keep the user logged in and guard pages.
**Tasks:**
- Store the access token in memory; auto-refresh on 401
- `useAuth` hook / context with `user`, `login`, `logout`
- Next.js middleware redirects unauthenticated users from `/dashboard/*` to `/login`
**Done when:** Refreshing the page keeps you logged in, and protected pages redirect when logged out.
**Depends on:** M10, M12

### M14 · Google OAuth
**Goal:** "Continue with Google" login.
**Tasks:**
- Create OAuth credentials in Google Cloud Console (free)
- `GET /auth/google/login` → Google → `GET /auth/google/callback`
- Find or create the user by `google_id`/email; issue tokens
- Google button on the login/signup pages
**Done when:** You can log in with a Google account.
**Depends on:** M13

---

## Phase 2 — Organizations & Multi-Tenancy

### M15 · Organization Model
**Goal:** Workspaces for businesses.
**Tasks:**
- `organizations` and `memberships` tables + migration
- Auto-create an organization (role = owner) on signup
- `GET /orgs` lists the user's orgs; `POST /orgs` creates one
**Done when:** A new user automatically has one organization they own.
**Depends on:** M11

### M16 · Tenant Scoping
**Goal:** Every request is tied to one organization.
**Tasks:**
- Frontend sends an `X-Organization-Id` header
- `get_current_org` dependency checks membership and returns `(org, role)`
- `require_role("admin")` dependency helper
- Test: a user cannot access an org they are not a member of (403)
**Done when:** Tenant tests pass.
**Depends on:** M15

### M17 · Team Invitations
**Goal:** Owners can add team members.
**Tasks:**
- `invitations` table; `POST /orgs/{id}/invitations` creates a token link
- `POST /invitations/{token}/accept`
- List and remove members; change roles
- (No email sending in v1; show the copyable invite link)
**Done when:** A second user can join an org through an invite link with the correct role.
**Depends on:** M16

### M18 · Dashboard Shell
**Goal:** Main app layout.
**Tasks:**
- Sidebar: Knowledge Base, Assistants, Conversations, Analytics, Evaluation, Settings
- Org switcher dropdown (stores the selected org)
- Team settings page (members + invite)
**Done when:** You can navigate between empty dashboard pages and switch orgs.
**Depends on:** M13, M17

---

## Phase 3 — Knowledge Base Ingestion

### M19 · File Storage Service
**Goal:** Save uploaded files.
**Tasks:**
- `storage_service.py` with `upload`, `download`, `delete`, using `boto3` against MinIO
- Path format: `{org_id}/{document_id}/{filename}`
**Done when:** A unit test uploads and downloads a file from MinIO.
**Depends on:** M02, M03

### M20 · Document Model & Upload API
**Goal:** Users can upload files.
**Tasks:**
- `documents` table (status: `pending`, `processing`, `ready`, `failed`)
- `POST /documents/upload` (PDF, DOCX, TXT; max 10 MB; validate MIME type)
- `GET /documents`, `GET /documents/{id}`, `DELETE /documents/{id}` (tenant-scoped)
**Done when:** An uploaded file is stored in MinIO and a `pending` document row is created.
**Depends on:** M16, M19

### M21 · Background Worker Setup
**Goal:** Run long tasks outside the request.
**Tasks:**
- Install ARQ; `app/workers/main.py` with `WorkerSettings`
- A test task `ping_task`; enqueue it from an endpoint
- Add the worker run command (`arq app.workers.main.WorkerSettings`)
**Done when:** An enqueued task runs in the worker and logs output.
**Depends on:** M02, M03

### M22 · PDF Text Extraction
**Goal:** Get text out of PDFs, page by page.
**Tasks:**
- `parsers/pdf_parser.py` returns `[{page: 1, text: "..."}]`
- Basic cleaning (whitespace, broken hyphenation, repeated headers)
**Done when:** A unit test extracts the correct text and page numbers from a sample PDF.
**Depends on:** M03

### M23 · DOCX & TXT Extraction
**Goal:** Support Word and text files.
**Tasks:**
- `parsers/docx_parser.py` (paragraphs + headings as metadata)
- `parsers/txt_parser.py`
- `parsers/__init__.py` picks the parser by file type
**Done when:** Unit tests pass for sample DOCX and TXT files.
**Depends on:** M22

### M24 · Website URL Ingestion
**Goal:** Add web pages as knowledge.
**Tasks:**
- `POST /documents/url` (validate URL, block localhost/private IPs)
- `parsers/web_parser.py` using `httpx` + `trafilatura` (main content + title)
**Done when:** Adding a public URL creates a document with extracted text.
**Depends on:** M20, M23

### M25 · Text Chunking
**Goal:** Split text into retrievable pieces.
**Tasks:**
- `chunking/recursive.py` using `RecursiveCharacterTextSplitter` (≈500 tokens, 50 overlap)
- Keep metadata on every chunk: page, heading, chunk_index
- (Optional, later) `chunking/semantic.py` for experiments
**Done when:** A unit test produces chunks with the correct metadata and no empty chunks.
**Depends on:** M22

### M26 · Duplicate Detection
**Goal:** Avoid processing the same content twice.
**Tasks:**
- SHA-256 hash of the normalized text, stored in `documents.content_hash`
- If the same hash exists in the same org, mark the document as a duplicate and skip it
**Done when:** Uploading the same file twice does not create duplicate chunks.
**Depends on:** M20

### M27 · Embedding Service
**Goal:** Turn text into vectors, locally and for free.
**Tasks:**
- `services/embeddings.py` using FastEmbed `BAAI/bge-small-en-v1.5`
- Methods `embed_documents(list)` and `embed_query(str)`, with batching
- Load the model once at startup (singleton)
**Done when:** A unit test returns 384-dimension vectors.
**Depends on:** M03

### M28 · Chunk Storage & Indexes
**Goal:** Store chunks with vectors and keyword-search data.
**Tasks:**
- `chunks` table: `embedding vector(384)`, `tsv tsvector` (generated column)
- HNSW index on `embedding` (cosine), GIN index on `tsv`, index on `organization_id`
**Done when:** The migration runs and the indexes exist.
**Depends on:** M06, M20

### M29 · Ingestion Pipeline
**Goal:** Connect all ingestion steps into one job.
**Tasks:**
- `ingest_document` worker task: download → parse → dedupe → chunk → embed → save
- Update status at each stage; save the error message on failure
- Enqueue automatically after upload or URL add
- `POST /documents/{id}/retry`
**Done when:** Uploading a PDF ends with status `ready` and chunks in the DB.
**Depends on:** M21, M24, M25, M26, M27, M28

### M30 · Knowledge Base UI
**Goal:** Manage documents from the dashboard.
**Tasks:**
- Drag-and-drop upload + "Add URL" dialog
- Documents table: title, type, status badge, chunk count, date, delete
- Poll status every few seconds while documents are processing
- Document detail view showing its chunks
**Done when:** You can upload files and watch them become `ready` in the UI.
**Depends on:** M18, M29

---

## Phase 4 — RAG Engine & Chat

### M31 · LLM Service
**Goal:** One interface for all LLM calls.
**Tasks:**
- `services/llm.py` using LiteLLM: `complete()` and `stream()`
- Groq as primary, Gemini as fallback; retry with backoff on 429
- Model names and keys come from `.env`
**Done when:** A script gets a response from Groq, and falls back to Gemini when Groq is disabled.
**Depends on:** M03

### M32 · Dense (Vector) Retrieval
**Goal:** Find chunks by meaning.
**Tasks:**
- `retrieval/dense.py`: embed the query → pgvector cosine search, filtered by `organization_id`
- Returns `[{chunk_id, content, score, document, page}]`
**Done when:** A test query returns relevant chunks from the right org only.
**Depends on:** M27, M29

### M33 · Basic Answer Endpoint
**Goal:** First working RAG answer.
**Tasks:**
- Prompt template: system rules + numbered sources + question
- Rules: answer only from sources, cite as `[1]`, say "I don't know" if not found
- `POST /chat/ask` returns `{answer, citations[]}` (non-streaming)
**Done when:** Asking about an uploaded document returns a correct answer with citations.
**Depends on:** M31, M32

### M34 · Conversations & Messages
**Goal:** Save chat history.
**Tasks:**
- `conversations` and `messages` tables
- `POST /conversations`, `GET /conversations`, `GET /conversations/{id}/messages`
- `/chat` saves both the user and assistant messages with citations
**Done when:** Chat history persists and can be reloaded.
**Depends on:** M33

### M35 · Streaming Responses
**Goal:** Stream answers token by token.
**Tasks:**
- `POST /chat/stream` returns Server-Sent Events
- Events: `token`, `citations`, `done`, `error`
- Save the full message once streaming finishes
**Done when:** `curl` shows tokens arriving one by one.
**Depends on:** M34

### M36 · Chat UI (Dashboard)
**Goal:** Test the assistant inside the dashboard.
**Tasks:**
- Chat page with message list, input, and streaming rendering
- Clickable citation badges that show the source snippet, document, and page
- Conversation list in a side panel
**Done when:** You can chat with streaming answers and inspect the citations.
**Depends on:** M30, M35

### M37 · Keyword Search
**Goal:** Find exact terms such as product codes and policy names.
**Tasks:**
- `retrieval/keyword.py` using `plainto_tsquery` + `ts_rank_cd`, org-filtered
**Done when:** A query with an exact rare term returns the matching chunk at the top.
**Depends on:** M28

### M38 · Hybrid Search with RRF
**Goal:** Combine dense and keyword results.
**Tasks:**
- `retrieval/fusion.py`: Reciprocal Rank Fusion, `score = Σ 1 / (60 + rank)`
- `retrieval/hybrid.py` runs both searches concurrently, then fuses them
**Done when:** A unit test with mock rankings produces the correct fused order.
**Depends on:** M32, M37

### M39 · Cross-Encoder Reranking
**Goal:** Reorder the top results by true relevance.
**Tasks:**
- `retrieval/reranker.py` using a local cross-encoder (bge-reranker-base)
- Rerank the top 20–30 fused chunks down to the top 5–8
- Config flag to turn reranking on or off
**Done when:** Reranking changes the order for a test query and improves the top result.
**Depends on:** M38

### M40 · Query Rewriting
**Goal:** Handle follow-up questions like "what about laptops?"
**Tasks:**
- `retrieval/rewriter.py`: the LLM turns question + last N messages into a standalone query
- Skip rewriting for the first message in a conversation
**Done when:** A follow-up question retrieves the correct context.
**Depends on:** M31, M34

### M41 · Full Retrieval Pipeline
**Goal:** Connect all retrieval steps.
**Tasks:**
- `retrieval/pipeline.py`: rewrite → hybrid → rerank → context builder
- Config object (`use_rewrite`, `use_keyword`, `use_rerank`, `top_k`) for experiments
- Chat endpoints use the pipeline
**Done when:** Chat uses the full pipeline and each stage can be toggled by config.
**Depends on:** M39, M40

### M42 · Retrieval Logging
**Goal:** Record what was retrieved for debugging and analytics.
**Tasks:**
- `retrieval_logs` table: query, rewritten query, chunk IDs, scores, latency per stage
- A "Debug" panel in the dashboard chat shows the log
**Done when:** Every answer has a retrieval log visible in the UI.
**Depends on:** M41

---

## Phase 5 — Assistant & Embeddable Widget

### M43 · Assistant Model & API
**Goal:** Configurable assistants per organization.
**Tasks:**
- `assistants` table: name, system prompt, tone, welcome message, theme color, avatar
- CRUD endpoints (admin+)
- The chat pipeline uses the assistant's settings
**Done when:** Changing an assistant's tone changes how it answers.
**Depends on:** M41

### M44 · Assistant Settings UI
**Goal:** Customize assistants visually.
**Tasks:**
- Assistant list + create/edit form
- Live preview chat panel
**Done when:** You can create and customize an assistant from the dashboard.
**Depends on:** M36, M43

### M45 · Public API Keys
**Goal:** Secure public access for the widget.
**Tasks:**
- `api_keys` table: `public_key`, `allowed_domains[]`
- Generate / regenerate keys in the UI
- `get_assistant_from_public_key` dependency checks the key + `Origin` header
**Done when:** Requests from a non-allowed domain are rejected.
**Depends on:** M43

### M46 · Public Chat API & Rate Limiting
**Goal:** Endpoints the widget calls.
**Tasks:**
- `POST /public/chat/stream` (public key auth, anonymous visitor session ID)
- Redis rate limit, e.g. 20 messages per minute per visitor
- Conversations are marked `channel = widget`
**Done when:** The widget endpoint streams answers and returns 429 when the limit is exceeded.
**Depends on:** M35, M45

### M47 · Embed Chat Page
**Goal:** A standalone chat page for the iframe.
**Tasks:**
- Next.js route `/embed/[assistantId]` with a minimal layout
- Applies the assistant's theme and welcome message; uses the public API
**Done when:** Opening `/embed/<id>?key=<key>` shows a working chat.
**Depends on:** M46

### M48 · Widget Script
**Goal:** One-line installation on any website.
**Tasks:**
- `public/widget.js`: floating button that opens the iframe chat panel
- Reads `data-assistant-id` and `data-key` from the script tag
- "Install" tab in the dashboard with a copyable snippet
- Test on a plain `test.html` page
**Done when:** Pasting the snippet into an HTML file shows a working chat bubble.
**Depends on:** M47

---

## Phase 6 — Analytics & Feedback

### M49 · User Feedback
**Goal:** Collect answer ratings.
**Tasks:**
- `feedback` table; `POST /messages/{id}/feedback` (dashboard + public)
- Thumbs up/down buttons in both chat UIs; optional comment on thumbs down
**Done when:** Ratings are saved and shown on messages.
**Depends on:** M36, M47

### M50 · Unanswered Question Detection
**Goal:** Find knowledge gaps.
**Tasks:**
- Flag a message as unanswered if: the top rerank score is below a threshold, OR the answer says "I don't know", OR it got a thumbs down
- Store `is_unanswered` on the message
**Done when:** Questions outside the knowledge base get flagged.
**Depends on:** M42, M49

### M51 · Analytics API
**Goal:** Aggregate usage data.
**Tasks:**
- `GET /analytics/overview`: conversations, messages, feedback rate, unanswered rate (date range)
- `GET /analytics/timeseries`: messages per day
- `GET /analytics/unanswered`: list of flagged questions
**Done when:** The endpoints return correct numbers for seeded test data.
**Depends on:** M50

### M52 · Analytics Dashboard
**Goal:** Visualize usage.
**Tasks:**
- KPI cards + messages-per-day chart (Recharts)
- Unanswered questions table with an "Add document" shortcut
- Conversations browser (read past chats)
**Done when:** The analytics page shows live data.
**Depends on:** M18, M51

---

## Phase 7 — RAG Evaluation

### M53 · Evaluation Dataset
**Goal:** Store test questions with known answers.
**Tasks:**
- `eval_datasets` and `eval_questions` tables + CRUD API
- UI to add questions manually or import a CSV
- (Optional) Generate questions from documents with the LLM
**Done when:** You can create a dataset of 20+ questions.
**Depends on:** M30

### M54 · Retrieval Metrics
**Goal:** Measure retrieval quality without an LLM.
**Tasks:**
- `evaluation/retrieval_metrics.py`: precision@k, recall@k, MRR, hit rate
- Compare retrieved document IDs against `relevant_document_ids`
**Done when:** Unit tests confirm the metric math on known examples.
**Depends on:** M41, M53

### M55 · RAGAS Evaluation Runner
**Goal:** Measure answer quality.
**Tasks:**
- `evaluation/ragas_runner.py`: faithfulness, answer relevancy, context precision, context recall
- Groq/Gemini as the judge LLM; small batches with backoff (rate limits)
- Run as a background job; save results in `eval_runs`
**Done when:** An evaluation run completes and stores all metrics.
**Depends on:** M21, M54

### M56 · Retrieval Comparison Experiments
**Goal:** Prove that the advanced pipeline is better.
**Tasks:**
- Run the same dataset with configs: dense only / hybrid / hybrid + rerank / + rewrite
- Experiments page: table + bar chart comparing metrics across configs
**Done when:** The page shows a side-by-side comparison of at least 3 configs.
**Depends on:** M55

### M57 · Live Hallucination Check
**Goal:** Flag possibly unsupported answers in production.
**Tasks:**
- After an answer, a lightweight LLM check asks: "Is every claim supported by the sources?"
- Run it asynchronously in the worker; store `faithfulness_flag` on the message
- Show a warning icon on flagged messages in the dashboard
**Done when:** A deliberately unsupported answer gets flagged.
**Depends on:** M31, M34

---

## Phase 8 — Quality & Launch

### M58 · Backend Tests
**Goal:** Confidence in core logic.
**Tasks:**
- pytest + httpx `AsyncClient`, with a separate test database
- Tests: auth flow, tenant isolation, ingestion pipeline, fusion, metrics
**Done when:** `pytest` passes with coverage of the core services.
**Depends on:** M41

### M59 · CI Pipeline
**Goal:** Automatic checks on every push.
**Tasks:**
- GitHub Actions: ruff + pytest (with a Postgres service), eslint + `next build`
**Done when:** A green CI badge appears in the README.
**Depends on:** M58

### M60 · Deployment
**Goal:** A live demo at $0.
**Tasks:**
- Frontend → Vercel
- Backend + worker → Hugging Face Spaces (Docker) or Render
- DB → Supabase (enable pgvector); Redis → Upstash; files → Supabase Storage / R2
- Production environment variables, CORS, secure cookies
**Done when:** The public demo URL works end to end, including the widget.
**Depends on:** M48, M59

### M61 · Documentation & Portfolio
**Goal:** Make the project interview-ready.
**Tasks:**
- README: features, architecture diagram, retrieval pipeline, tech stack, setup steps
- Evaluation results table (dense vs hybrid vs rerank)
- Demo video / GIF; seed script with a sample "TechStore" knowledge base
- Add to portfolio site
**Done when:** A stranger can clone, run, and understand the project from the README.
**Depends on:** M60

---

## 14. Module Summary

| Phase | Modules | Outcome |
|-------|---------|---------|
| 0 · Setup | M01–M07 | Running frontend, backend, DB, infra |
| 1 · Auth | M08–M14 | Email + Google login |
| 2 · Orgs | M15–M18 | Multi-tenant workspaces, teams, dashboard shell |
| 3 · Ingestion | M19–M30 | Upload files/URLs → chunks + vectors |
| 4 · RAG | M31–M42 | Hybrid search, reranking, streaming chat with citations |
| 5 · Widget | M43–M48 | Custom assistants embedded on any website |
| 6 · Analytics | M49–M52 | Feedback, unanswered questions, usage dashboard |
| 7 · Evaluation | M53–M57 | Metrics, RAGAS, experiments, hallucination flags |
| 8 · Launch | M58–M61 | Tests, CI, free deployment, docs |

**MVP milestone:** M01–M36 gives a working multi-tenant RAG chat with citations (dense retrieval only).
**Portfolio milestone:** M01–M61 (all modules) adds advanced retrieval, the widget, analytics, full evaluation including the live hallucination check, tests, CI, a live deployment and docs.
