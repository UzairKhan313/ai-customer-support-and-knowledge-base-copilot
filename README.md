# AI Customer Support & Knowledge Base Copilot

A multi-tenant SaaS platform where businesses create AI support assistants
grounded in their own documents, using an advanced RAG pipeline
(hybrid search, reranking, citations) and embedded on any website.

> 🚧 Work in progress. See [PROGRESS.md](docs/PROGRESS.md).

## Tech Stack
- **Frontend:** Next.js, TypeScript, Tailwind CSS, shadcn/ui
- **Backend:** FastAPI, SQLAlchemy, Alembic, ARQ
- **Data:** PostgreSQL + pgvector, Redis, RustFS (S3-compatible storage)
- **AI:** FastEmbed (local embeddings), cross-encoder reranker, Groq / Gemini via LiteLLM

## Project Structure
```
├── backend/            # FastAPI app
├── frontend/           # Next.js app
├── docs/               # PRD and PROGRESS.md (module tracker)
└── docker-compose.yml  # Local infrastructure
```

## Getting Started
### 1. Start infrastructure
```bash
cp .env.example .env      # then fill in your values
docker compose up -d
```

| Service | URL |
|---|---|
| PostgreSQL | localhost:5432 |
| Redis | localhost:6379 |
| Storage API (S3) | http://localhost:9000 |
| Storage console | http://localhost:9001 |

### 2. Run the backend
```bash
cd backend
uv sync
uv run python -m alembic upgrade head    # apply database migrations
uv run python -m uvicorn app.main:app --reload --port 8000
```
API docs: http://localhost:8000/docs

Lint & format:
```bash
uv run python -m ruff check .
uv run python -m ruff format .
```

Database migrations:
```bash
uv run python -m alembic upgrade head        # apply all migrations
uv run python -m alembic revision --autogenerate -m "describe change"   # create a new one
```

Tests:
```bash
uv run python -m pytest
```

### 3. Run the frontend
```bash
cd frontend
cp .env.example .env.local
npm install
npm run dev
```
App: http://localhost:3000


Background worker (separate terminal):
```bash
uv run python -m arq app.workers.main.WorkerSettings --watch app
```