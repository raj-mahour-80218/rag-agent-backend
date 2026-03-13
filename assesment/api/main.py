import json
import os
from pathlib import Path
from typing import Optional

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

load_dotenv()

app = FastAPI(
    title="Cyber Ireland Intelligence System",
    description="Agentic RAG backend for the Cyber Ireland 2022 report.",
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

_orchestrator = None
_ready = False
_startup_error: str | None = None


@app.on_event("startup")
async def startup() -> None:
    global _orchestrator, _ready, _startup_error
    try:
        from etl.vectorstore import VectorStore
        from agent.orchestrator import AgentOrchestrator

        persist_dir = os.getenv("CHROMA_PERSIST_DIR", "./data/chromadb")
        pages_path = Path(os.getenv("PAGES_JSON", "./data/pages.json"))

        if not pages_path.exists():
            _startup_error = (
                f"pages.json not found at {pages_path}. "
                "Run the ETL pipeline first: python -m etl.ingest"
            )
            return

        with open(pages_path, encoding="utf-8") as fh:
            pages = json.load(fh)

        store = VectorStore(persist_dir=persist_dir)
        if not store.is_populated():
            _startup_error = "Vector store is empty. Run: python -m etl.ingest"
            return

        _orchestrator = AgentOrchestrator(store, pages)
        _ready = True
        print(f"[API] Ready. {store.count()} chunks, {len(pages)} pages.")

    except Exception as exc:
        _startup_error = str(exc)
        print(f"[API] Startup error: {exc}")


class QueryRequest(BaseModel):
    query: str
    session_id: Optional[str] = None


class QueryResponse(BaseModel):
    answer: str
    session_id: str
    trace_file: str


@app.get("/health")
def health() -> dict:
    if _ready:
        return {"status": "ready"}
    if _startup_error:
        return {"status": "error", "detail": _startup_error}
    return {"status": "initializing"}


@app.post("/query", response_model=QueryResponse)
def query(req: QueryRequest) -> QueryResponse:
    if not _ready:
        detail = _startup_error or "System is still initializing."
        raise HTTPException(status_code=503, detail=detail)
    try:
        result = _orchestrator.query(req.query, session_id=req.session_id)
    except EnvironmentError as exc:
        raise HTTPException(status_code=503, detail=str(exc))
    return QueryResponse(
        answer=result["answer"],
        session_id=result["session_id"],
        trace_file=result["trace_file"],
    )


@app.post("/chat", response_model=QueryResponse)
def chat(req: QueryRequest) -> QueryResponse:
    return query(req)
