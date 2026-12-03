"""Steps 03–04: classical retrieval and source mapping.

Lexical (BM25) and dense (Chroma) results are fused with Reciprocal Rank Fusion,
then passages explicitly linked to the detected disease / formulation are boosted.
The retriever also decides whether there is *enough evidence* to answer at all.
"""
from __future__ import annotations

import logging
import os
import pickle
from dataclasses import dataclass, field
from typing import Any

from .. import db
from ..config import settings
from .disk_index import DiskBM25Index
from .lexical import BM25Index
from .query import INTENT_SECTIONS, QueryAnalysis
from .vector import VectorIndex

log = logging.getLogger(__name__)
RRF_K = 60


def load_trusted_bm25_cache() -> BM25Index | None:
    """Load the cache baked into a Docker image without duplicating the corpus in RAM.

    This is safe for an immutable deployment image where the database and cache are
    built together. Local development continues to validate the cache against data.
    """
    if os.environ.get("AYUR_BM25_CACHE_TRUSTED", "").lower() != "true":
        return None
    path = settings.index_dir / "bm25.pkl"
    try:
        with path.open("rb") as f:
            cached = pickle.load(f)
        return cached["index"]
    except Exception as e:
        log.warning("Trusted BM25 cache unavailable at %s: %s", path, e)
        return None


def load_or_build_bm25(passages: list[dict[str, Any]]) -> BM25Index:
    """Cache the BM25 index next to the database; rebuilt when the database changes."""
    import hashlib
    import pickle

    sig = hashlib.sha1(("|".join(f"{p['id']}:{len(p.get('sanskrit') or '')}:{len(p.get('hindi') or '')}:"
                                 f"{len(p.get('english') or '')}:{len(p.get('linked_terms', []))}" for p in passages)
                        ).encode()).hexdigest()
    path = settings.index_dir / "bm25.pkl"
    try:
        with path.open("rb") as f:
            cached = pickle.load(f)
        if cached.get("sig") == sig:
            return cached["index"]
    except Exception:
        pass
    idx = BM25Index().build(passages)
    try:
        settings.index_dir.mkdir(parents=True, exist_ok=True)
        with path.open("wb") as f:
            pickle.dump({"sig": sig, "index": idx}, f, protocol=pickle.HIGHEST_PROTOCOL)
    except Exception:
        log.warning("Could not cache the BM25 index at %s", path)
    return idx


@dataclass
class Hit:
    passage: dict[str, Any]
    score: float
    lexical: float = 0.0
    coverage: float = 0.0
    vector_similarity: float | None = None
    linked_to: list[str] = field(default_factory=list)  # entity names this passage is curated under
    sections: list[str] = field(default_factory=list)

    def summary(self) -> dict[str, Any]:
        return {"id": self.passage["id"], "citation": self.passage["citation"], "score": round(self.score, 4),
                "lexical": round(self.lexical, 3), "coverage": round(self.coverage, 2),
                "vector_similarity": None if self.vector_similarity is None else round(self.vector_similarity, 3),
                "linked_to": self.linked_to, "sections": self.sections}


@dataclass
class Evidence:
    sufficient: bool
    reason: str
    detail: str = ""
    unmatched_terms: list[str] = field(default_factory=list)  # query words found in no indexed passage


@dataclass
class RetrievalResult:
    hits: list[Hit]
    evidence: Evidence


class Retriever:
    def __init__(self) -> None:
        self.bm25 = BM25Index()
        self.vectors = VectorIndex()
        self.dictionary: list[dict[str, Any]] = []
        self.status: dict[str, Any] = {}
        self.translated: set[str] = set()

    def load(self) -> "Retriever":
        self.bm25 = DiskBM25Index.open_if_exists(settings.index_dir / "bm25.sqlite3")
        if self.bm25 is not None:
            self.translated = db.translated_passage_ids()
        else:
            self.bm25 = load_trusted_bm25_cache()
        if self.bm25 is not None and not isinstance(self.bm25, DiskBM25Index):
            # In the deployed image, database and index were built together. Read
            # only the small translated-ID set instead of materializing all rows.
            self.translated = db.translated_passage_ids()
        elif self.bm25 is None:
            passages = db.all_passages()
            self.translated = {p["id"] for p in passages if p.get("hindi") or p.get("english")}
            self.bm25 = load_or_build_bm25(passages)
            del passages
        self.dictionary = db.entity_dictionary()
        self.vectors.load()
        self.status = {"lexical": f"ok ({len(self.bm25)} passages)", "vector": self.vectors.reason}
        log.info("Retriever ready: %s", self.status)
        return self

    def _allowed(self) -> set[str] | None:
        if not settings.verified_only:
            return None
        return {p["id"] for p in db.all_passages() if p["verification_status"] == "verified"}

    def retrieve(self, qa: QueryAnalysis, k: int | None = None) -> RetrievalResult:
        k = k or settings.top_k
        allowed = self._allowed()
        lex = self.bm25.search(qa.query, k=25, allowed=allowed)
        vec = self.vectors.search(qa.query, k=25, allowed=allowed)

        fused: dict[str, float] = {}
        for rank, h in enumerate(lex):
            fused[h.passage_id] = fused.get(h.passage_id, 0) + 1 / (RRF_K + rank + 1)
        for rank, h in enumerate(vec):
            fused[h.passage_id] = fused.get(h.passage_id, 0) + 1 / (RRF_K + rank + 1)

        # Curated entity links: the strongest signal we have.
        linked: dict[str, dict[str, list[str]]] = {}
        entity_link_count: dict[str, int] = {}
        wanted_sections = set().union(*(INTENT_SECTIONS.get(i, set()) for i in qa.intents)) if qa.intents else set()
        for ent in qa.entities:
            links = [(pid, sec) for pid, sec in db.passages_for_entity(ent.kind, ent.id)
                     if allowed is None or pid in allowed]
            entity_link_count[ent.name] = len(links)
            for pid, sec in links:
                info = linked.setdefault(pid, {"names": [], "sections": []})
                info["names"].append(ent.name)
                info["sections"].append(sec)
                if sec == "other":            # the passage only mentions the disease
                    boost = 1.5 / (RRF_K + 1)
                else:
                    boost = 3 / (RRF_K + 1)
                    if sec in wanted_sections or (ent.kind == "yoga"):
                        boost += 1 / (RRF_K + 1)
                fused[pid] = fused.get(pid, 0) + boost

        # among curated links, prefer passages for which the book gives a translation
        if linked:
            for pid in linked:
                if pid in self.translated:
                    fused[pid] = fused.get(pid, 0) + 0.5 / (RRF_K + 1)
        lex_by_id = {h.passage_id: h for h in lex}
        vec_by_id = {h.passage_id: h for h in vec}
        ranked = sorted(fused.items(), key=lambda kv: kv[1], reverse=True)
        if ranked:
            cutoff = ranked[0][1] * 0.25
            ranked = [kv for kv in ranked if kv[1] >= cutoff]
        if qa.entities and len(ranked) > k:
            # keep several books in view: at most ceil(k/2) passages per text, in rank order
            cap, per_text, picked = -(-k // 2), {}, []
            for pid, score in ranked:
                t = pid.split(".", 1)[0]
                if per_text.get(t, 0) < cap:
                    picked.append((pid, score))
                    per_text[t] = per_text.get(t, 0) + 1
                if len(picked) >= k:
                    break
            ranked = picked
        hits: list[Hit] = []
        for pid, score in ranked[:k]:
            p = db.get_passage(pid)
            if not p:
                continue
            lh, vh = lex_by_id.get(pid), vec_by_id.get(pid)
            info = linked.get(pid, {"names": [], "sections": []})
            hits.append(Hit(passage=p, score=score, lexical=lh.score if lh else 0.0, coverage=lh.coverage if lh else 0.0,
                            vector_similarity=vh.similarity if vh else None,
                            linked_to=sorted(set(info["names"])), sections=sorted(set(info["sections"]))))

        return RetrievalResult(hits=hits, evidence=self._judge(qa, hits, entity_link_count))

    def _judge(self, qa: QueryAnalysis, hits: list[Hit], entity_link_count: dict[str, int]) -> Evidence:
        if qa.entities:
            empty = [n for n, c in entity_link_count.items() if c == 0]
            if empty and len(empty) == len(entity_link_count):
                return Evidence(False, "no_indexed_references",
                                f"{', '.join(empty)} is in the catalogue, but no classical passages are indexed for it yet.")
            return Evidence(True, "entity_match", f"Curated references found for {', '.join(n for n, c in entity_link_count.items() if c)}.")
        keys = coverage_keys(qa.query)
        if not keys:
            return Evidence(False, "too_vague", "Please name a disease (e.g. Pandu) or a formulation (e.g. Punarnava Mandura).")
        if not hits:
            return Evidence(False, "no_match", "No indexed passage matches this question.")
        # A query word that occurs in no indexed passage is usually the real topic of the question
        # (e.g. 'constipation' in 'Triphala churna for constipation'), so demand stronger overlap.
        from ..translit import words as _words
        from .text_utils import content_keys as _ck
        surface = {_ck(w)[0]: w for w in _words(qa.query) if _ck(w)}
        unmatched = [surface.get(k, k) for k in keys if not self.bm25.has_key(k)]
        needed = settings.min_query_coverage if not unmatched else max(settings.min_query_coverage, 0.75)
        best_cov = max(h.coverage for h in hits)
        best_vec = max((h.vector_similarity or 0.0) for h in hits)
        if best_cov >= needed:
            return Evidence(True, "lexical_coverage", f"Top passage covers {best_cov:.0%} of the query terms.", unmatched)
        if best_vec >= settings.min_vector_similarity:
            return Evidence(True, "semantic_similarity", f"Top passage similarity {best_vec:.2f}.", unmatched)
        missing = f" Not found in any indexed passage: {', '.join(unmatched)}." if unmatched else ""
        return Evidence(False, "low_relevance",
                        f"The closest passages cover only {best_cov:.0%} of the query terms (needed {needed:.0%}).{missing}", unmatched)
