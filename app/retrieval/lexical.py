"""Pure-Python BM25 over phonetic word keys and character trigrams.

Always available (no dependencies), deterministic, and works across Devanagari,
IAST and casual romanisation because every token is a phonetic key.
"""
from __future__ import annotations

import math
from collections import Counter
from dataclasses import dataclass
from typing import Any

from .text_utils import content_keys, index_tokens


def passage_search_text(p: dict[str, Any]) -> str:
    parts = [
        p.get("sanskrit") or "", p.get("translit") or "", p.get("english") or "", p.get("hindi") or "",
        p.get("interpretation") or "", p.get("adhyaya_title") or "", p.get("text_name") or "",
        p.get("sthana") or "", " ".join(p.get("linked_terms", [])),
    ]
    return "\n".join(parts)


@dataclass
class LexicalHit:
    passage_id: str
    score: float
    coverage: float = 0.0


class BM25Index:
    """BM25 with an inverted index (token → postings), fast enough for tens of thousands of verses."""

    def __init__(self, k1: float = 1.4, b: float = 0.75):
        self.k1, self.b = k1, b
        self.ids: list[str] = []
        self.lens: list[int] = []
        self.word_keys: list[set[str]] = []
        self.postings: dict[str, list[tuple[int, int]]] = {}
        self.avgdl = 0.0

    def build(self, passages: list[dict[str, Any]]) -> "BM25Index":
        self.__init__(self.k1, self.b)
        for i, p in enumerate(passages):
            text = passage_search_text(p)
            toks = index_tokens(text)
            self.ids.append(p["id"])
            self.lens.append(len(toks))
            self.word_keys.append(set(content_keys(text, min_len=2)))
            for tok, f in Counter(toks).items():
                self.postings.setdefault(tok, []).append((i, f))
        self.avgdl = (sum(self.lens) / len(self.lens)) if self.lens else 0.0
        return self

    def __len__(self) -> int:
        return len(self.ids)

    def has_key(self, query_key: str) -> bool:
        """Check corpus vocabulary without constructing another corpus-wide set."""
        from .text_utils import key_matches

        return any(key_matches(query_key, keys) for keys in self.word_keys)

    def _idf(self, tok: str) -> float:
        n, df = len(self.ids), len(self.postings.get(tok, ()))
        return math.log(1 + (n - df + 0.5) / (df + 0.5))

    def search(self, query: str, k: int = 20, allowed: set[str] | None = None) -> list[LexicalHit]:
        from .text_utils import coverage, coverage_keys

        q_tf = Counter(index_tokens(query))
        if not q_tf or not self.ids:
            return []
        q_keys = coverage_keys(query)
        scores: dict[int, float] = {}
        avg = self.avgdl or 1
        for tok, qn in q_tf.items():
            plist = self.postings.get(tok)
            if not plist:
                continue
            w = (2.0 if tok.startswith("w:") else 1.0) * qn * self._idf(tok)
            for i, f in plist:
                dl = self.lens[i]
                scores[i] = scores.get(i, 0.0) + w * f * (self.k1 + 1) / (f + self.k1 * (1 - self.b + self.b * dl / avg))
        ranked = sorted(scores.items(), key=lambda kv: kv[1], reverse=True)
        hits: list[LexicalHit] = []
        for i, sc in ranked:
            if allowed is not None and self.ids[i] not in allowed:
                continue
            hits.append(LexicalHit(self.ids[i], sc, coverage(q_keys, self.word_keys[i])))
            if len(hits) >= k:
                break
        return hits
