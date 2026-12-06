# AI Customer Support & Knowledge Base Copilot

A multi-tenant SaaS platform where businesses create AI support assistants
grounded in their own documents, using an advanced RAG pipeline
(hybrid search, reranking, citations) and embedded on any website.

> 🚧 Work in progress. See [PROGRESS.md](PROGRESS.md).

## Tech Stack
- **Frontend:** Next.js, TypeScript, Tailwind CSS, shadcn/ui
- **Backend:** FastAPI, SQLAlchemy, Alembic, ARQ
- **Data:** PostgreSQL + pgvector, Redis, MinIO
- **AI:** FastEmbed (local embeddings), cross-encoder reranker, Groq / Gemini via LiteLLM

## Project Structure
```
├── backend/    # FastAPI app
├── frontend/   # Next.js app
├── docs/       # PRD and documentation
└── PROGRESS.md # Module progress tracker
```

## Getting Started
_Setup instructions will be added as modules are completed._