"""
PDF Extractor - Pulls text and tables from each page using pdfplumber.

Design rationale: pdfplumber gives us word-level bounding boxes, which lets us
separate table cells from flowing text without double-counting. Tables are
converted to Markdown so the same text representation works for both vector
embedding and human-readable traces.
"""

import pdfplumber
from pathlib import Path
from typing import Any


def _table_to_markdown(table_data: list[list]) -> str:
    """Convert a raw pdfplumber table (list-of-lists) to a GitHub-flavoured markdown table."""
    if not table_data:
        return ""

    cleaned = []
    for row in table_data:
        cleaned.append([str(cell).strip().replace("\n", " ") if cell is not None else "" for cell in row])

    if not cleaned:
        return ""

    header = cleaned[0]
    col_count = len(header)
    lines = [
        "| " + " | ".join(header) + " |",
        "| " + " | ".join(["---"] * col_count) + " |",
    ]
    for row in cleaned[1:]:
        # Pad or trim to match header column count
        padded = (row + [""] * col_count)[:col_count]
        lines.append("| " + " | ".join(padded) + " |")

    return "\n".join(lines)


def _bbox_overlaps(table_bbox: tuple, word: dict, tolerance: int = 3) -> bool:
    """Return True if a word's bounding box overlaps with a table bounding box."""
    tx0, ttop, tx1, tbottom = table_bbox
    return (
        word["x0"] >= tx0 - tolerance
        and word["top"] >= ttop - tolerance
        and word["x1"] <= tx1 + tolerance
        and word["bottom"] <= tbottom + tolerance
    )


def extract_pdf(pdf_path: str) -> list[dict[str, Any]]:
    """
    Extract every page of *pdf_path* and return a list of page dicts, each with:
      - page_num  (int, 1-indexed)
      - text      (str, narrative text excluding table cells)
      - tables    (list of {markdown, raw} dicts)
    """
    pdf_path = Path(pdf_path)
    if not pdf_path.exists():
        raise FileNotFoundError(f"PDF not found: {pdf_path}")

    pages: list[dict[str, Any]] = []

    with pdfplumber.open(str(pdf_path)) as pdf:
        for page_num, page in enumerate(pdf.pages, start=1):
            tables_raw = page.find_tables()
            table_bboxes = [t.bbox for t in tables_raw] if tables_raw else []

            # --- narrative text (words outside table bounding boxes) ---
            words = page.extract_words() or []
            text_words = []
            for word in words:
                if not any(_bbox_overlaps(bb, word) for bb in table_bboxes):
                    text_words.append(word["text"])
            text = " ".join(text_words).strip()

            # --- tables ---
            extracted_tables = []
            for tbl in tables_raw:
                raw_data = tbl.extract()
                if raw_data:
                    extracted_tables.append(
                        {
                            "markdown": _table_to_markdown(raw_data),
                            "raw": raw_data,
                        }
                    )

            pages.append(
                {
                    "page_num": page_num,
                    "text": text,
                    "tables": extracted_tables,
                }
            )

    return pages
