"""
ETL Pipeline entrypoint.

Usage:
    python -m etl.ingest                              # uses PDF_PATH from .env
    python -m etl.ingest ./data/cyberireland_2022.pdf  # explicit path

Steps
-----
1. Extract: pdfplumber pulls text + tables from every page.
2. Transform: Chunk narrative text with a sliding window; keep each table intact.
3. Load: Embed with sentence-transformers and persist in ChromaDB.

Intermediate artefact: data/pages.json — the raw per-page extraction result.
The agent's keyword-search and page-retrieval tools read this file directly,
so we always have a ground-truth fallback independent of the vector index.
"""

import json
import os
import sys
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()


def run(pdf_path: str | None = None) -> None:
    pdf_path = pdf_path or os.getenv("PDF_PATH", "./data/cyberireland_2022.pdf")
    persist_dir = os.getenv("CHROMA_PERSIST_DIR", "./data/chromadb")

    # --- imports here so the module can be imported without heavy deps loading ---
    from etl.pdf_extractor import extract_pdf
    from etl.chunker import chunk_pages
    from etl.vectorstore import VectorStore

    print(f"[ETL] Extracting: {pdf_path}")
    pages = extract_pdf(pdf_path)
    print(f"[ETL] Extracted {len(pages)} pages")

    # Save raw extraction for keyword / page-level lookups
    data_dir = Path("./data")
    data_dir.mkdir(exist_ok=True)
    pages_path = data_dir / "pages.json"
    with open(pages_path, "w", encoding="utf-8") as fh:
        # raw table list-of-lists is JSON-serialisable; exclude nothing
        json.dump(pages, fh, indent=2, ensure_ascii=False, default=str)
    print(f"[ETL] Saved raw pages -> {pages_path}")

    print("[ETL] Chunking ...")
    chunks = chunk_pages(pages)
    text_chunks = sum(1 for c in chunks if c["chunk_type"] == "text")
    table_chunks = sum(1 for c in chunks if c["chunk_type"] == "table")
    print(f"[ETL] {len(chunks)} chunks  ({text_chunks} text, {table_chunks} table)")

    print("[ETL] Embedding + storing ...")
    store = VectorStore(persist_dir=persist_dir)
    total = store.add_chunks(chunks)
    print(f"[ETL] Vector store now contains {total} items")
    print("[ETL] Ingestion complete!")


if __name__ == "__main__":
    pdf_arg = sys.argv[1] if len(sys.argv) > 1 else None
    run(pdf_arg)
