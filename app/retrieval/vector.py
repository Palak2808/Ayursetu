"""Optional dense retrieval: multilingual sentence embeddings stored in ChromaDB.

Enabled when `chromadb` and `sentence-transformers` are installed and an index
has been built with `python -m ingest.build_index`. If anything is missing the
app keeps working on BM25 alone and reports `vector: unavailable` in /api/health.
"""
from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Any

from ..config import settings
from .lexical import passage_search_text

log = logging.getLogger(__name__)
COLLECTION = "ayursetu_passages"


@dataclass
class VectorHit:
    passage_id: str
    similarity: float


class VectorIndex:
    def __init__(self) -> None:
        self.available = False
        self.reason = "not initialised"
        self._model = None
        self._collection = None

    def _embedder(self):
        if self._model is None:
            from sentence_transformers import SentenceTransformer  # type: ignore

            self._model = SentenceTransformer(settings.embed_model)
        return self._model

    def _is_e5(self) -> bool:
        return "e5" in settings.embed_model.lower()

    def _client(self):
        import chromadb  # type: ignore

        return chromadb.PersistentClient(path=str(settings.index_dir / "chroma"))

    def load(self) -> "VectorIndex":
        if not settings.use_vectors:
            self.reason = "disabled by AYUR_USE_VECTORS=off"
            return self
        try:
            client = self._client()
            self._collection = client.get_collection(COLLECTION)
            if self._collection.count() == 0:
                self.reason = "index empty: run python -m ingest.build_index"
                return self
            self._embedder()
            self.available, self.reason = True, "ok"
        except ImportError as e:
            self.reason = f"optional dependency missing ({e.name}); pip install -r requirements-vector.txt"
        except Exception as e:  # collection missing, model download failure, …
            self.reason = f"unavailable: {e}"
        if not self.available:
            log.info("Vector search off: %s", self.reason)
        return self

    def build(self, passages: list[dict[str, Any]]) -> int:
        client = self._client()
        try:
            client.delete_collection(COLLECTION)
        except Exception:
            pass
        col = client.create_collection(COLLECTION, metadata={"hnsw:space": "cosine"})
        model = self._embedder()
        prefix = "passage: " if self._is_e5() else ""
        docs = [prefix + passage_search_text(p) for p in passages]
        embs = model.encode(docs, normalize_embeddings=True, batch_size=32, show_progress_bar=True).tolist()
        col.add(ids=[p["id"] for p in passages], embeddings=embs,
                metadatas=[{"text_id": p["text_id"], "status": p["verification_status"]} for p in passages])
        self._collection, self.available, self.reason = col, True, "ok"
        return len(passages)

    def search(self, query: str, k: int = 20, allowed: set[str] | None = None) -> list[VectorHit]:
        if not self.available:
            return []
        prefix = "query: " if self._is_e5() else ""
        emb = self._embedder().encode([prefix + query], normalize_embeddings=True).tolist()
        res = self._collection.query(query_embeddings=emb, n_results=min(k * 2, max(1, self._collection.count())))
        hits = [VectorHit(pid, 1.0 - dist) for pid, dist in zip(res["ids"][0], res["distances"][0])]
        if allowed is not None:
            hits = [h for h in hits if h.passage_id in allowed]
        return hits[:k]
