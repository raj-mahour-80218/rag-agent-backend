"""
Vector Store wrapper around ChromaDB.

Model: all-MiniLM-L6-v2  (384-dim, fast, runs CPU-only, no API key needed)
Metric: cosine similarity

Why ChromaDB?
  - Zero-config local persistence; no separate server process required.
  - Native sentence-transformers integration via its embedding function helper.
  - Supports metadata filtering (chunk_type) so we can restrict searches to
    tables-only when the agent needs structured data.
"""

import chromadb
from chromadb.utils import embedding_functions
from typing import Any


_COLLECTION_NAME = "cyberireland_2022"
_MODEL_NAME = "all-MiniLM-L6-v2"
_BATCH_SIZE = 100


class VectorStore:
    def __init__(self, persist_dir: str = "./data/chromadb"):
        self._client = chromadb.PersistentClient(path=persist_dir)
        self._ef = embedding_functions.SentenceTransformerEmbeddingFunction(
            model_name=_MODEL_NAME
        )
        self._col = self._client.get_or_create_collection(
            name=_COLLECTION_NAME,
            embedding_function=self._ef,
            metadata={"hnsw:space": "cosine"},
        )

    # ------------------------------------------------------------------
    # Ingestion
    # ------------------------------------------------------------------

    def add_chunks(self, chunks: list[dict[str, Any]]) -> int:
        """Embed and store chunks. Returns total items in collection."""
        ids: list[str] = []
        docs: list[str] = []
        metas: list[dict] = []

        for chunk in chunks:
            ids.append(chunk["id"])
            docs.append(chunk["text"])
            metas.append(
                {
                    "page_num": chunk["page_num"],
                    "chunk_type": chunk["chunk_type"],
                    "chunk_index": chunk["chunk_index"],
                }
            )

        for i in range(0, len(ids), _BATCH_SIZE):
            self._col.add(
                ids=ids[i : i + _BATCH_SIZE],
                documents=docs[i : i + _BATCH_SIZE],
                metadatas=metas[i : i + _BATCH_SIZE],
            )

        return self._col.count()

    # ------------------------------------------------------------------
    # Retrieval
    # ------------------------------------------------------------------

    def search(
        self,
        query: str,
        n_results: int = 5,
        filter_type: str | None = None,
    ) -> list[dict[str, Any]]:
        """
        Semantic search. Optionally filter by chunk_type ('text' | 'table').
        Returns list of result dicts sorted by relevance (best first).
        """
        where = {"chunk_type": filter_type} if filter_type else None
        raw = self._col.query(
            query_texts=[query],
            n_results=min(n_results, self._col.count()),
            where=where,
        )

        results: list[dict[str, Any]] = []
        for idx, doc_id in enumerate(raw["ids"][0]):
            results.append(
                {
                    "id": doc_id,
                    "text": raw["documents"][0][idx],
                    "metadata": raw["metadatas"][0][idx],
                    "distance": raw["distances"][0][idx],
                }
            )
        return results

    def count(self) -> int:
        return self._col.count()

    def is_populated(self) -> bool:
        return self._col.count() > 0
