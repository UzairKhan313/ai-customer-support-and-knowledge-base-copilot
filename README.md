# AI Customer Support & Knowledge Base Copilot

[![CI](https://github.com/UzairKhan313/ai-customer-support-and-knowledge-base-copilot/actions/workflows/ci.yml/badge.svg)](https://github.com/UzairKhan313/ai-customer-support-and-knowledge-base-copilot/actions/workflows/ci.yml)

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

### 2. Run the backend (Linux / WSL)
The backend runs in Ubuntu (WSL) because the AI libraries need Linux on Windows.
```bash
cd backend
export UV_PROJECT_ENVIRONMENT="$HOME/.venvs/copilot-backend"   # optional: venv outside the repo
uv sync
uv run alembic upgrade head
uv run uvicorn app.main:app --reload --port 8000
```
Background worker (separate terminal):
```bash
uv run arq app.workers.main.WorkerSettings --watch app
```
Tests and lint:
```bash
uv run pytest                       # needs Postgres running (uses its own copilot_test database)
uv run pytest --cov                 # + coverage report: which lines the tests never ran
uv run ruff check . && uv run ruff format .
```
Tests use fake LLMs, so they never spend your Groq/Gemini quota. Tests that need Redis,
object storage or a downloaded model skip themselves when it isn't available.

The same checks run on GitHub for every push (`.github/workflows/ci.yml`): backend lint +
tests, and frontend lint + type check + production build. The badge above shows the result.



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


