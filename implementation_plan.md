# RAG System — FastAPI Microservice & Convex Integration

Build a FastAPI microservice in `fast-api/` that handles PDF processing (via Datalab API), web scraping (via Crawl4AI), and exposes endpoints for the Next.js frontend / Convex backend. Also add Convex schema tables for URL ingestion tracking.

## User Review Required

> [!IMPORTANT]
> **Datalab API Key**: The existing `scan_book.py` hardcodes the API key `RWf8CAdF_iA5_1pcAgMvPfsnqCyTgZZ-r2NzBXigkpM`. Should this be moved to the `.env.local` in `fast-api/` or kept as-is? Answer: Yes move into .env.local

> [!IMPORTANT]
> **PDF Upload Flow Change**: Currently the frontend uploads a pre-made zip of Datalab JSON output. The new flow will accept raw PDFs, send them to Datalab API via FastAPI, and process the JSON response locally. This means the existing frontend upload component will need changes. Should I also update the frontend upload UI, or only build the backend for now? Answer: update the frontend upload UI

> [!WARNING]
> **Crawl4AI Playwright**: Playwright chromium is being installed (~180MB). On deploy (Railway/Render), you'll need a Docker setup that includes Playwright browsers.

## Open Questions

1. **ChromaDB**: The plan mentions `POST /query` hitting a ChromaDB collection. Do you want a local ChromaDB instance running alongside FastAPI, or should all vector search go through Convex's existing `vectorIndex`? Given Convex already has `by_embedding` on chunks, I'd recommend **skipping ChromaDB** and routing all search through Convex. Answer: NO CHROMADB collection or implementation do everything using convex

2. **Embedding model**: The existing system uses `qwen/qwen3-embedding-8b` via OpenRouter (4096 dimensions). Should the FastAPI scraper reuse the same OpenRouter embedding call, or do you want a different embedding path for scraped content? Answer: Yes

3. **Session memory**: Your Convex schema already has `chatSessions`, `messages` with `by_sessionId_and_createdAt` index, and the chat route already fetches history and passes it to the LLM. **Phase 1 and Phase 2 from your plan are already implemented.** Do you want me to modify anything, or is this just about the FastAPI + scraping + PDF parts? Answer: Memory part is already implemented and is using this. Move into the FastAPI + scraping parts.

---

## Proposed Changes

### FastAPI Microservice (`fast-api/`)

#### [NEW] [main.py](file:///f:/Rag-Project/RBCB/fast-api/main.py)
FastAPI app entry point with CORS config. Registers all route blueprints.

#### [NEW] [routes/scrape.py](file:///f:/Rag-Project/RBCB/fast-api/routes/scrape.py)
`POST /scrape` — Accepts a URL, crawls with Crawl4AI's pruning filter, returns `fit_markdown`, page title, URL, and scraper method. Falls back to full Playwright crawl if initial result is too short.

#### [NEW] [routes/pdf.py](file:///f:/Rag-Project/RBCB/fast-api/routes/pdf.py)
`POST /pdf/scan` — Accepts a PDF file upload, submits to Datalab Marker API, polls for completion, returns the JSON result + base64 images. This replaces the manual `scan_book.py` workflow.

`GET /pdf/status/{request_id}` — Polls Datalab for a previously submitted PDF's status (for long-running jobs).

#### [NEW] [routes/embed.py](file:///f:/Rag-Project/RBCB/fast-api/routes/embed.py)
`POST /embed` — Accepts an array of text strings, calls OpenRouter embeddings API (same `qwen/qwen3-embedding-8b` model), returns embedding vectors. This gives the Python side access to the same embeddings used by the Next.js frontend.

#### [NEW] [services/crawler.py](file:///f:/Rag-Project/RBCB/fast-api/services/crawler.py)
Crawl4AI wrapper with content pruning strategy. Uses `AsyncWebCrawler` + `PruningContentFilter` with configurable threshold. Returns structured result with raw/fit markdown, metadata.

#### [NEW] [services/datalab.py](file:///f:/Rag-Project/RBCB/fast-api/services/datalab.py)
Async Datalab API client — `submit_pdf()`, `poll_until_done()`, `save_output()`. Extracted from `scan_book.py` as async service functions.

#### [NEW] [services/convex_client.py](file:///f:/Rag-Project/RBCB/fast-api/services/convex_client.py)
Python Convex client wrapper using the `convex` Python package. Handles writing chunks, sections, and books back to Convex after processing.

#### [NEW] [.env.local](file:///f:/Rag-Project/RBCB/fast-api/.env.local) (modify existing)
Add `DATALAB_API_KEY`, `OPENROUTER_API_KEY`, `FASTAPI_PORT=8000`.

#### [NEW] [requirements.txt](file:///f:/Rag-Project/RBCB/fast-api/requirements.txt)
Pin all Python dependencies for reproducible installs.

---

### Convex Schema Additions (`convex/`)

#### [MODIFY] [schema.ts](file:///f:/Rag-Project/RBCB/convex/schema.ts)
Add `ingestedUrls` table:
```typescript
ingestedUrls: defineTable({
  url: v.string(),
  status: v.union(v.literal("scraping"), v.literal("embedding"), v.literal("done"), v.literal("error")),
  scrapedAt: v.optional(v.number()),
  errorMessage: v.optional(v.string()),
  chunkIds: v.optional(v.array(v.id("chunks"))),
  source: v.union(v.literal("web_scrape"), v.literal("pdf_upload")),
})
  .index("by_url", ["url"])
  .index("by_status", ["status"])
```

#### [NEW] [ingestedUrls.ts](file:///f:/Rag-Project/RBCB/convex/ingestedUrls.ts)
Mutations: `create`, `updateStatus`, `findByUrl`. Used by FastAPI to check/track URL ingestion state.

---

### URL Detection Integration

#### [MODIFY] [route.ts](file:///f:/Rag-Project/RBCB/app/api/chat/route.ts)
Add URL extraction before the RAG pipeline runs:
1. Extract URLs from user message via regex
2. For each URL, call Convex `ingestedUrls.findByUrl` to check if already scraped
3. If new, call FastAPI `POST /scrape` → get markdown → chunk → embed → store in Convex
4. Then proceed with normal vector search (scraped content is now searchable)

---

## Architecture Diagram

```
┌──────────────┐     ┌──────────────────┐     ┌─────────────┐
│  Next.js App │────▶│  /api/chat/route  │────▶│   Convex    │
│  (Frontend)  │     │  (RAG Pipeline)   │     │  (DB + Vec) │
└──────────────┘     └────────┬─────────┘     └─────────────┘
                              │                       ▲
                    URL found?│                       │ store chunks
                              ▼                       │
                     ┌─────────────────┐              │
                     │  FastAPI :8000   │──────────────┘
                     │  /scrape         │
                     │  /pdf/scan       │
                     │  /embed          │
                     └─────────────────┘
                              │
                    ┌─────────┴─────────┐
                    ▼                   ▼
              ┌──────────┐      ┌────────────┐
              │ Crawl4AI │      │ Datalab API│
              │(Headless)│      │  (Marker)  │
              └──────────┘      └────────────┘
```

## Implementation Order

1. **FastAPI skeleton** — `main.py` with health check, CORS, `.env.local` loading
2. **Datalab service** — Port `scan_book.py` to async, expose as `POST /pdf/scan`
3. **Crawl4AI service** — Web scraper with pruning, expose as `POST /scrape`  
4. **Embed route** — Proxy to OpenRouter embeddings
5. **Convex Python client** — Write-back for chunks/sections/books
6. **Convex schema** — Add `ingestedUrls` table
7. **Chat route integration** — URL detection → scrape → ingest → search

## Verification Plan

### Automated Tests
- `curl http://localhost:8000/health` — health check
- `curl -X POST http://localhost:8000/scrape -d '{"url":"https://en.wikipedia.org/wiki/RAG"}'` — test scraper
- `curl -X POST http://localhost:8000/pdf/scan -F "file=@test.pdf"` — test PDF pipeline
- Run `npx convex dev` and verify schema deploys without errors

### Manual Verification
- Upload a PDF through FastAPI and confirm chunks appear in Convex dashboard
- Paste a URL in chat and verify it gets scraped and becomes searchable
- Run `venv\Scripts\uvicorn main:app --reload` and verify all endpoints respond
