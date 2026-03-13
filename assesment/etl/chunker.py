"""
Document Chunker

Strategy
--------
* Narrative text  → sliding-window word chunks (~500 words, 50-word overlap).
  Preserves page provenance metadata so the agent can cite exact page numbers.
* Tables           → one chunk per table; the entire markdown table is kept intact
  so structural relationships (column headers ↔ values) are never broken across
  chunk boundaries. This is critical for the regional comparison query.
"""

from typing import Any


def _split_text(text: str, chunk_size: int = 500, overlap: int = 50) -> list[str]:
    words = text.split()
    if not words:
        return []
    chunks: list[str] = []
    start = 0
    while start < len(words):
        end = min(start + chunk_size, len(words))
        chunks.append(" ".join(words[start:end]))
        if end == len(words):
            break
        start += chunk_size - overlap
    return chunks


def chunk_pages(
    pages: list[dict[str, Any]],
    chunk_size: int = 500,
    overlap: int = 50,
) -> list[dict[str, Any]]:
    """
    Convert a list of page dicts (from pdf_extractor) into a flat list of
    chunk dicts ready for embedding and storage.

    Each chunk dict has:
      id          – stable unique string identifier
      text        – the text to embed / retrieve
      page_num    – source page number (1-indexed)
      chunk_type  – "text" | "table"
      chunk_index – position within the page
    """
    chunks: list[dict[str, Any]] = []

    for page in pages:
        page_num = page["page_num"]

        # ---- narrative text ----
        if page.get("text"):
            for i, text in enumerate(_split_text(page["text"], chunk_size, overlap)):
                if text.strip():
                    chunks.append(
                        {
                            "id": f"text_p{page_num}_c{i}",
                            "text": text,
                            "page_num": page_num,
                            "chunk_type": "text",
                            "chunk_index": i,
                        }
                    )

        # ---- tables (one chunk each) ----
        for j, table in enumerate(page.get("tables", [])):
            markdown = table.get("markdown", "")
            if markdown.strip():
                chunks.append(
                    {
                        "id": f"table_p{page_num}_t{j}",
                        "text": f"[TABLE — page {page_num}]\n{markdown}",
                        "page_num": page_num,
                        "chunk_type": "table",
                        "chunk_index": j,
                    }
                )

    return chunks
