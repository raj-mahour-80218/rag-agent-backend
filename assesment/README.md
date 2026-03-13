# Cyber Ireland 2022 — Agentic Intelligence System

An autonomous Python backend that ingests the **Cyber Ireland 2022 State of the Cyber Security Sector in Ireland** report and answers complex, multi-step queries using a Claude-powered tool-use agent.

---

## Quick Start

### 1. Prerequisites
- Python 3.11+
- An [Anthropic API key](https://console.anthropic.com)

### 2. Install dependencies
```bash
pip install -r requirements.txt
```

### 3. Configure environment
```bash
cp .env.example .env
# Edit .env and set ANTHROPIC_API_KEY=sk-ant-...
```

### 4. Download the PDF
```bash
python scripts/download_pdf.py
```
> If the automatic download fails, place the PDF manually at `data/cyberireland_2022.pdf`.

### 5. Run the ETL pipeline
```bash
python -m etl.ingest
```
This extracts text + tables from the PDF, chunks them, embeds them with `all-MiniLM-L6-v2`, and stores everything in a local ChromaDB instance (`data/chromadb/`). It also saves a raw extraction to `data/pages.json` for keyword and page-level lookups.

### 6. Run the three evaluation queries
```bash
python scripts/run_test_queries.py
```
Answers and full traces are written to `logs/`.

### 7. Start the API server
```bash
uvicorn api.main:app --reload --port 8000
```

#### Example request
```bash
curl -X POST http://localhost:8000/query \
  -H "Content-Type: application/json" \
  -d '{"query": "What is the total number of cybersecurity jobs reported?"}'
```

---

## Architecture

```
PDF
 │
 ▼
etl/pdf_extractor.py   ← pdfplumber (text + markdown tables, per-page)
 │
 ▼
etl/chunker.py         ← sliding-window text chunks + intact table chunks
 │
 ▼
etl/vectorstore.py     ← ChromaDB + sentence-transformers embeddings
 │
 ▼  (data/pages.json saved for keyword/page lookups)
 │
 ▼
agent/orchestrator.py  ← Claude claude-sonnet-4-6 tool-use loop
     │
     ├─ search_knowledge_base  → semantic vector search
     ├─ get_page_content       → deterministic page retrieval + citation
     ├─ calculate              → safe AST math evaluator (no LLM arithmetic)
     └─ search_by_keyword      → exact substring match on raw text + tables
 │
 ▼
api/main.py            ← FastAPI: POST /query, POST /chat, GET /health
```

---

## Architecture Justification

### ETL Strategy

| Choice | Rationale |
|--------|-----------|
| **pdfplumber** | Provides word-level bounding boxes, enabling us to separate table cells from narrative text without double-counting. Superior table detection versus PyPDF2 or raw pdfminer. |
| **Hybrid chunking** | Text uses a 500-word sliding window (50-word overlap) to stay within embedding model limits while preserving sentence continuity. Tables are kept as single atomic chunks — splitting a table across chunk boundaries would destroy column-header relationships critical for the regional comparison query. |
| **Dual storage** | Chunks go into ChromaDB for semantic search. The raw `pages.json` is kept for exact keyword lookups and page-level retrieval — a fallback that is immune to embedding quality issues. |

### Embedding & Vector Store

| Choice | Rationale |
|--------|-----------|
| **sentence-transformers / all-MiniLM-L6-v2** | Fast (CPU-only), free, 384-dim embeddings with strong performance on domain-specific numerical text. No external API call required for retrieval. |
| **ChromaDB** | Zero-infrastructure local persistence; native sentence-transformers integration; supports metadata filters (`chunk_type`) so the agent can restrict searches to tables only. |

### Agent Framework

| Choice | Rationale |
|--------|-----------|
| **Claude claude-sonnet-4-6 tool-use** | Native multi-step reasoning with explicit tool invocations gives full auditability — every tool call and its result are logged. The model reliably decides *when* to call tools rather than generating answers from memory. |
| **Dedicated `calculate` tool** | LLMs are known to hallucinate arithmetic. The `calculate` tool parses the expression with Python's `ast` module into a restricted node-type allow-list, then evaluates it — guaranteeing correct results for CAGR, percentages, and ratios without code injection risk. |
| **Four-tool design** | Each tool targets a distinct retrieval modality: semantic fuzzy search, deterministic page retrieval, precise arithmetic, and exact string matching. This gives the agent multiple strategies to cross-verify facts before answering. |

---

## Evaluation Scenarios

### Test 1 — The Verification Challenge
> *"What is the total number of jobs reported, and where exactly is this stated?"*

The agent performs a semantic search, retrieves the relevant passage, then calls `get_page_content` on the matching page to extract a verbatim quote and an exact page citation.

### Test 2 — The Data Synthesis Challenge
> *"Compare the concentration of 'Pure-Play' firms in the South-West vs the National Average."*

The agent searches specifically for tables (`filter_type='table'`), locates the regional breakdown table, extracts the South-West row and the national total/average column, then uses `calculate` to compute the ratio.

### Test 3 — The Forecasting Challenge
> *"What is the required CAGR to hit the 2030 job target from the 2022 baseline?"*

The agent retrieves the 2022 baseline figure and the 2030 target, then calls `calculate` with the expression `(target/baseline)**(1/8) - 1` (8 years: 2030 − 2022). The LLM never touches the arithmetic.

---

## Execution Logs / Traces

After running `scripts/run_test_queries.py`, three structured JSON traces are written to `logs/`:

| File | Contents |
|------|----------|
| `logs/trace_test_1.json` | Step-by-step tool calls + results for the verification query |
| `logs/trace_test_2.json` | Regional table retrieval + synthesis trace |
| `logs/trace_test_3.json` | CAGR extraction + calculation trace |
| `logs/test_results_summary.json` | All three answers + metadata in one file |

Each trace contains:
```json
{
  "session_id": "test_1",
  "query": "...",
  "timestamp": "...",
  "model": "claude-sonnet-4-6",
  "steps": [
    {
      "step": 1,
      "stop_reason": "tool_use",
      "tool_calls": [
        { "tool": "search_knowledge_base", "input": {...}, "output": {...} }
      ]
    },
    ...
  ],
  "final_answer": "..."
}
```

---

## Limitations & Production Roadmap

| Limitation | Production Fix |
|------------|---------------|
| **Single-threaded agent** — requests block while the agent loop runs | Move agent execution to a background task queue (Celery / ARQ); return a job ID immediately and poll for results |
| **In-process ChromaDB** — not safe for multi-worker deployments | Deploy a standalone Chroma server or migrate to Pinecone / Weaviate |
| **No conversation memory** — each `/query` call is stateless | Add a Redis-backed conversation history keyed by `session_id` |
| **PDF re-extraction on code change** — no incremental ingestion | Hash each page; only re-embed pages that changed |
| **No auth / rate limiting** | Add JWT middleware and a token-bucket rate limiter |
| **pdfplumber table detection is heuristic** — complex merged-cell tables may be mis-parsed | Add a post-processing validation step that compares row/column counts; fall back to OCR (Tesseract / AWS Textract) for pages where extraction confidence is low |
| **Embedding model is English-only** | Swap to `multilingual-e5-large` if the document corpus expands to other languages |
| **Fixed chunk size** | Implement semantic chunking (split at sentence boundaries detected by spaCy) for better retrieval quality |

---

## Project Structure

```
.
├── api/
│   └── main.py              FastAPI app (endpoints + startup)
├── agent/
│   ├── orchestrator.py      Agent loop + trace logging
│   ├── tool_executor.py     Tool implementations (search, calculate, etc.)
│   └── tools.py             Claude tool-use schema definitions
├── etl/
│   ├── pdf_extractor.py     pdfplumber extraction
│   ├── chunker.py           Text + table chunking
│   ├── vectorstore.py       ChromaDB wrapper
│   └── ingest.py            ETL entrypoint
├── scripts/
│   ├── download_pdf.py      PDF downloader
│   └── run_test_queries.py  Runs the 3 evaluation queries
├── data/                    (gitignored) PDF + ChromaDB + pages.json
├── logs/                    (gitignored) JSON traces
├── .env.example
├── requirements.txt
└── README.md
```
